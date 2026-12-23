"""OpenAI Chat Completions and compatible servers."""

from typing import Any
import re, json
from openai import AsyncOpenAI, APIStatusError
from app.services.model_runtime import Call


def build(profile, *, streaming: bool = False) -> AsyncOpenAI:
    kwargs: dict[str, Any] = {
        "api_key": profile.api_key,
        "timeout": 120.0 if streaming else 90.0,
        "max_retries": 0,
    }
    if profile.base_url:
        kwargs["base_url"] = profile.base_url
    return AsyncOpenAI(**kwargs)


def _extract_reasoning_text(obj: Any) -> str:
    """Extract thinking/reasoning delta from OpenAI-compatible relays (DeepSeek/Gemini/Claude)."""
    if obj is None:
        return ""
    for attr in ("reasoning_content", "reasoning", "thinking"):
        val = getattr(obj, attr, None)
        if isinstance(val, str) and val:
            return val
    extra = getattr(obj, "model_extra", None)
    if isinstance(extra, dict):
        for key in ("reasoning_content", "reasoning", "thinking"):
            val = extra.get(key)
            if isinstance(val, str) and val:
                return val
    return ""


ALLOWED_SAMPLING_KEYS = {
    "temperature",
    "top_p",
    "max_tokens",
    "presence_penalty",
    "frequency_penalty",
}


def _build_request_kwargs(
    extra_params: dict[str, Any],
    *,
    sampling_overrides: dict[str, Any] | None = None,
    temperature_override: float | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {}
    for k in ALLOWED_SAMPLING_KEYS:
        v = extra_params.get(k)
        if v is not None and v != "":
            params[k] = v

    if sampling_overrides:
        for k, v in sampling_overrides.items():
            if k in ALLOWED_SAMPLING_KEYS and v is not None and v != "":
                params[k] = v

    if temperature_override is not None:
        params["temperature"] = temperature_override

    extra_body: dict[str, Any] = {}
    custom_eb = extra_params.get("custom_extra_body")
    if isinstance(custom_eb, dict):
        extra_body.update(custom_eb)
    elif isinstance(custom_eb, str) and custom_eb.strip():
        try:
            parsed_eb = json.loads(custom_eb)
            if isinstance(parsed_eb, dict):
                extra_body.update(parsed_eb)
        except json.JSONDecodeError:
            pass

    reasoning_effort = str(extra_params.get("reasoning_effort") or "").strip().lower()
    if reasoning_effort in ("minimal", "low", "medium", "high"):
        params["reasoning_effort"] = reasoning_effort

    thinking_enabled = bool(extra_params.get("thinking_enabled", False))
    raw_budget = extra_params.get("thinking_budget")
    if thinking_enabled and raw_budget is not None:
        try:
            budget = max(0, int(raw_budget))
        except (TypeError, ValueError):
            budget = 0
        if budget > 0:
            extra_body["thinking"] = {"type": "enabled", "budget_tokens": budget}
            # Ensure max_tokens gives headroom beyond thinking budget when explicitly set
            if "max_tokens" in params:
                try:
                    if int(params["max_tokens"]) <= budget:
                        params["max_tokens"] = budget + 2048
                except (TypeError, ValueError):
                    pass

    if extra_body:
        params["extra_body"] = extra_body

    return params


async def _request_completion(
    client: AsyncOpenAI,
    profile,
    messages: list[dict[str, str]],
    *,
    call: Call,
    stream: bool,
    sampling_overrides: dict[str, Any] | None = None,
    temperature: float | None = None,
) -> Any:
    """Retry once only for a provider rejection naming an optional parameter."""
    params = _build_request_kwargs(
        profile.extra_params, sampling_overrides=sampling_overrides, temperature_override=temperature
    )
    from .structured import output

    structured, schema = output(profile)
    if structured and "response_format" not in params.get("extra_body", {}):
        params["response_format"] = (
            {
                "type": "json_schema",
                "json_schema": {"name": profile.output, "strict": True, "schema": schema},
            }
            if schema
            else {"type": "json_object"}
        )
    if (
        stream
        and profile.extra_params.get("stream_usage", True)
        and "stream_options" not in params.get("extra_body", {})
    ):
        params["stream_options"] = {"include_usage": True}
    try:
        return await client.chat.completions.create(
            model=profile.model_name, messages=messages, stream=stream, **params
        )
    except APIStatusError as exc:
        if exc.status_code not in (400, 422):
            raise
        detail = str(exc.body or exc).lower()
        # Preserve unrelated custom provider settings. Never replay timeouts,
        # authentication failures or quota errors as compatibility requests.
        if not any(
            word in detail
            for word in (
                "unsupported",
                "not supported",
                "does not support",
                "unknown parameter",
                "unrecognized",
                "not permitted",
                "extra_forbidden",
                "不支持",
            )
        ):
            raise
        extra = params.get("extra_body", {})
        names = set(re.findall(r"[a-z0-9_-]+", detail))
        rejected = [key for key in extra if key.lower() in names]
        if "stream_options" in params and names.intersection({"include_usage", "stream_options"}):
            del params["stream_options"]
        elif "reasoning_effort" in names and "reasoning_effort" in params:
            del params["reasoning_effort"]
        elif "response_format" in names and "response_format" in params:
            del params["response_format"]
        elif not rejected:
            raise
        call.fallback = True
        if rejected:
            remaining = {key: value for key, value in extra.items() if key not in rejected}
            if remaining:
                params["extra_body"] = remaining
            else:
                del params["extra_body"]
        return await client.chat.completions.create(
            model=profile.model_name, messages=messages, stream=stream, **params
        )


async def events(client, profile, messages, *, call, stream, sampling_overrides, temperature):
    response = await _request_completion(
        client,
        profile,
        messages,
        call=call,
        stream=stream,
        temperature=temperature,
        sampling_overrides=sampling_overrides,
    )
    if not stream:
        call.observe(response)
        if response.choices:
            choice = response.choices[0]
            msg = choice.message
            if reasoning := _extract_reasoning_text(msg):
                yield "reasoning", reasoning
            if msg and msg.content:
                yield "content", msg.content
            if choice.finish_reason:
                yield "finish", str(choice.finish_reason)
        return

    async with response:
        async for chunk in response:
            call.observe(chunk)
            if not chunk.choices:
                continue
            choice = chunk.choices[0]
            delta = choice.delta
            if delta:
                if reasoning := _extract_reasoning_text(delta):
                    yield "reasoning", reasoning
                if delta.content:
                    yield "content", delta.content
            if choice.finish_reason:
                yield "finish", str(choice.finish_reason)

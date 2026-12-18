from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, AsyncIterator

from openai import APIStatusError, AsyncOpenAI

from app.db import db_session
from app.services.model_runtime import Call, model_request
from app.schemas.config import AgentRole


@dataclass
class ResolvedProfile:
    role: str
    base_url: str
    api_key: str
    model_name: str
    extra_params: dict[str, Any]


class LLMConfigError(ValueError):
    """Raised when no valid model profile is configured for the requested role."""


def _is_usable(row: Any) -> bool:
    return bool(row and row["api_key"].strip() and row["model_name"].strip())


def _parse_extra_params(raw: str | None) -> dict[str, Any]:
    try:
        parsed = json.loads(raw or "{}")
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _merge_extra_params(default_params: dict[str, Any], role_params: dict[str, Any]) -> dict[str, Any]:
    """Merge global default extra_params with per-role overrides (ignoring None/empty overrides)."""
    merged = dict(default_params)
    for k, v in role_params.items():
        if v is None:
            continue
        if isinstance(v, str) and not v.strip() and k in merged:
            continue
        merged[k] = v
    return merged


def resolve_profile(role: AgentRole) -> ResolvedProfile:
    """Resolve an agent role's API profile with fallback (danmaku -> state_clerk -> default)
    and merge global default model parameters with role-specific overrides."""
    candidate_roles = ["default"]
    if role == "danmaku":
        candidate_roles = ["danmaku", "state_clerk", "default"]
    elif role != "default":
        candidate_roles = [role, "default"]

    placeholders = ",".join("?" for _ in candidate_roles)
    with db_session() as conn:
        rows = conn.execute(
            f"""
            SELECT role, enabled, base_url, api_key, model_name, extra_params_json
            FROM api_profiles
            WHERE role IN ({placeholders})
            """,
            candidate_roles,
        ).fetchall()

    by_role = {row["role"]: row for row in rows}
    default_extra = _parse_extra_params(by_role["default"]["extra_params_json"]) if "default" in by_role else {}

    chosen = None
    for cand in candidate_roles:
        row = by_role.get(cand)
        if cand == "default":
            if _is_usable(row):
                chosen = row
                break
        elif row and int(row["enabled"]) == 1 and _is_usable(row):
            chosen = row
            break

    if chosen is None:
        raise LLMConfigError(
            f"未配置可用的模型（角色: {role}）。请先在设置 → API 与模型参数中填写默认主模型的 API Key 和 Model Name。"
        )

    role_extra = _parse_extra_params(chosen["extra_params_json"])
    if chosen["role"] == "default":
        # Even when falling back to default connection, apply role-specific extra_params overrides if present
        explicit_role_row = by_role.get(role)
        explicit_role_extra = _parse_extra_params(explicit_role_row["extra_params_json"]) if explicit_role_row else {}
        merged_extra = _merge_extra_params(default_extra, explicit_role_extra)
    else:
        merged_extra = _merge_extra_params(default_extra, role_extra)

    return ResolvedProfile(
        role=chosen["role"],
        base_url=chosen["base_url"].strip(),
        api_key=chosen["api_key"].strip(),
        model_name=chosen["model_name"].strip(),
        extra_params=merged_extra,
    )


def get_context_params(role: AgentRole = "narrator") -> dict[str, Any]:
    try:
        return resolve_profile(role).extra_params
    except LLMConfigError:
        # Offline preview still honors both default and narrator parameters.
        with db_session() as conn:
            rows = conn.execute("SELECT role, extra_params_json FROM api_profiles").fetchall()
        extra = {r["role"]: _parse_extra_params(r["extra_params_json"]) for r in rows}
        return _merge_extra_params(extra.get("default", {}), extra.get(role, {}))


def reserve_output(extra: dict[str, Any], sampling: dict[str, Any], words: int) -> int:
    params = _build_request_kwargs(extra, sampling_overrides=sampling)
    try:
        if int(params.get("max_tokens", 0)) > 0:
            return int(params["max_tokens"])
    except (TypeError, ValueError, OverflowError):
        pass
    thinking = params.get("extra_body", {}).get("thinking")
    budget = thinking.get("budget_tokens") if isinstance(thinking, dict) else 0
    return max(4096, int(words * 1.6) + 256) + (budget if isinstance(budget, int) and budget > 0 else 0)


def _build_client(profile: ResolvedProfile, *, streaming: bool = False) -> AsyncOpenAI:
    kwargs: dict[str, Any] = {
        "api_key": profile.api_key,
        "timeout": 120.0 if streaming else 90.0,
        "max_retries": 0 if streaming else 1,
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
    client: AsyncOpenAI, profile: ResolvedProfile, messages: list[dict[str, str]],
    *, call: Call, stream: bool, sampling_overrides: dict[str, Any] | None = None, temperature: float | None = None,
) -> Any:
    """Retry once only for a provider rejection naming an optional parameter."""
    params = _build_request_kwargs(profile.extra_params, sampling_overrides=sampling_overrides,
                                   temperature_override=temperature)
    if stream and profile.extra_params.get("stream_usage", True) and "stream_options" not in params.get("extra_body", {}):
        params["stream_options"] = {"include_usage": True}
    try:
        return await client.chat.completions.create(model=profile.model_name, messages=messages,
                                                    stream=stream, **params)
    except APIStatusError as exc:
        if exc.status_code not in (400, 422):
            raise
        detail = str(exc.body or exc).lower()
        # Preserve unrelated custom provider settings. Never replay timeouts,
        # authentication failures or quota errors as compatibility requests.
        if not any(word in detail for word in ("unsupported", "not supported", "does not support",
                                                "unknown parameter", "unrecognized", "not permitted",
                                                "extra_forbidden", "不支持")):
            raise
        extra = params.get("extra_body", {})
        names = set(re.findall(r"[a-z0-9_-]+", detail))
        rejected = [key for key in extra if key.lower() in names]
        if "stream_options" in params and names.intersection({"include_usage", "stream_options"}):
            del params["stream_options"]
        elif "reasoning_effort" in names and "reasoning_effort" in params:
            del params["reasoning_effort"]
        elif not rejected:
            raise
        call.fallback = True
        if rejected:
            remaining = {key: value for key, value in extra.items() if key not in rejected}
            if remaining:
                params["extra_body"] = remaining
            else:
                del params["extra_body"]
        return await client.chat.completions.create(model=profile.model_name, messages=messages,
                                                    stream=stream, **params)


async def stream_chat_events(
    role: AgentRole,
    messages: list[dict[str, str]],
    *,
    sampling_overrides: dict[str, Any] | None = None,
) -> AsyncIterator[tuple[str, str]]:
    """
    Stream typed events from an OpenAI-compatible endpoint:
      - ("reasoning", text): model internal thinking/reasoning token delta
      - ("content", text): visible assistant output token delta
      - ("finish", reason): stream finish_reason (e.g. stop / length / content_filter)
    Transparently uses non-streaming mode when `stream_enabled` is false.
    """
    profile = resolve_profile(role)
    use_stream = profile.extra_params.get("stream_enabled", True) is not False
    async with model_request(role, profile, use_stream, _build_client) as (client, call):
        response = await _request_completion(client, profile, messages, call=call, stream=use_stream,
                                             sampling_overrides=sampling_overrides)
        if not use_stream:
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


async def stream_chat_completion(
    role: AgentRole,
    messages: list[dict[str, str]],
    *,
    sampling_overrides: dict[str, Any] | None = None,
) -> AsyncIterator[str]:
    """Stream visible content text deltas from an OpenAI-compatible endpoint."""
    async for kind, text in stream_chat_events(
        role,
        messages,
        sampling_overrides=sampling_overrides,
    ):
        if kind == "content" and text:
            yield text


async def chat_completion(
    role: AgentRole,
    messages: list[dict[str, str]],
    *,
    temperature: float | None = None,
) -> str:
    """Non-streaming completion used by State Clerk, Lore Parser, Critique, and World Director."""
    profile = resolve_profile(role)
    async with model_request(role, profile, False, _build_client) as (client, call):
        resp = await _request_completion(client, profile, messages, call=call, stream=False, temperature=temperature)

        call.observe(resp)
    if not resp.choices or not resp.choices[0].message:
        return ""
    return resp.choices[0].message.content or ""

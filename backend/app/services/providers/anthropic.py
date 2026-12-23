"""Claude Messages. Only message_stop commits a streamed stop reason."""

from .native import NativeClient, post, model_id


def root(base):
    base = (base or "https://api.anthropic.com").rstrip("/")
    return base if base.endswith("/v1") else base + "/v1"


def headers(key):
    return {"x-api-key": key, "anthropic-version": "2023-06-01"}


def build(profile, *, streaming):
    return NativeClient(streaming)


async def list_models(client, base, key):
    ids = set()
    params = {"limit": 100}
    for _ in range(10):
        res = await client.get(root(base) + "/models", params=params, headers=headers(key))
        res.raise_for_status()
        obj = res.json()
        ids.update(item["id"] for item in obj["data"])
        if not obj.get("has_more") or not obj.get("last_id"):
            break
        params["after_id"] = obj["last_id"]
    return sorted(ids)


def payload(profile, messages, stream, sampling_overrides, temperature):
    params = {**profile.extra_params, **(sampling_overrides or {})}
    body = {
        "model": model_id(profile),
        "stream": stream,
        "max_tokens": int(params.get("max_tokens") or 4096),
        "messages": [
            {"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"
        ],
    }
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    if system:
        body["system"] = system
    temp = params.get("temperature") if temperature is None else temperature
    from .structured import output

    _, schema = output(profile)
    if schema:
        body["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    effort = params.get("reasoning_effort")
    if effort in ("minimal", "low", "medium", "high"):
        body["thinking"] = {"type": "adaptive"}
        body.setdefault("output_config", {})["effort"] = "low" if effort == "minimal" else effort
    elif params.get("thinking_enabled") and params.get("thinking_budget"):
        budget = max(1024, int(params["thinking_budget"]))
        body["thinking"] = {"type": "enabled", "budget_tokens": budget}
        if body["max_tokens"] <= budget:
            body["max_tokens"] = budget + 2048
    elif temp is not None:
        body["temperature"] = max(0, min(1, float(temp)))
    elif params.get("top_p") is not None:
        body["top_p"] = params["top_p"]
    return body


def observe(call, usage):
    if not usage:
        return
    if "input_tokens" in usage:
        call.cache_write_tokens = usage.get("cache_creation_input_tokens", 0)
        call.cached_tokens = usage.get("cache_read_input_tokens", 0)
        call.input_tokens = (
            usage["input_tokens"] + call.cached_tokens + usage.get("cache_creation_input_tokens", 0)
        )
    if "output_tokens" in usage:
        call.output_tokens = usage["output_tokens"]


def block(part):
    if part.get("type") in ("text", "text_delta") and part.get("text"):
        yield "content", part["text"]
    if part.get("type") in ("thinking", "thinking_delta") and part.get("thinking"):
        yield "reasoning", part["thinking"]


def finish(reason):
    return {
        "end_turn": "stop",
        "stop_sequence": "stop",
        "max_tokens": "length",
        "model_context_window_exceeded": "length",
        "refusal": "content_filter",
    }.get(reason, "interrupted")


async def events(client, profile, messages, *, call, stream, sampling_overrides, temperature):
    data = payload(profile, messages, stream, sampling_overrides, temperature)
    reason = None
    complete = False
    async with post(
        client, root(profile.base_url) + "/messages", headers(profile.api_key), data, stream
    ) as items:
        async for item in items:
            if complete:
                continue
            kind = item.get("type")
            if not stream or kind == "message":
                observe(call, item.get("usage"))
                for part in item.get("content", []):
                    for event in block(part):
                        yield event
                yield "finish", finish(item.get("stop_reason"))
                return
            if kind == "message_start":
                observe(call, item["message"].get("usage"))
            elif kind == "content_block_start":
                for event in block(item["content_block"]):
                    yield event
            elif kind == "content_block_delta":
                for event in block(item["delta"]):
                    yield event
            elif kind == "message_delta":
                reason = item["delta"].get("stop_reason", reason)
                observe(call, item.get("usage"))
            elif kind == "message_stop":
                # Drain SSE to HTTP EOF before releasing this connection to the pool.
                complete = True
        if complete:
            yield "finish", finish(reason)

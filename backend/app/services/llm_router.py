from __future__ import annotations

import json
from contextlib import aclosing
from dataclasses import dataclass, field, replace
from typing import Any, AsyncIterator

from app.services.providers import adapter
from app.services.providers.openai_chat import _build_request_kwargs

from app.db import db_session
from app.services.model_runtime import model_request, current_runtime
from app.services.providers.native import ProviderError
from openai import APIStatusError, APIConnectionError
import time
from app.schemas.config import AgentRole, Connection


@dataclass
class ResolvedProfile:
    role: str
    base_url: str
    api_key: str = field(repr=False)
    model_name: str
    extra_params: dict[str, Any]
    connection: Connection = field(default_factory=Connection)
    output: str | None = None


class LLMConfigError(ValueError):
    """Raised when no valid model profile is configured for the requested role."""


def _is_usable(row: Any) -> bool:
    return bool(
        row
        and row["model_name"].strip()
        and (
            row["api_key"].strip()
            or Connection.model_validate_json(row["connection_json"]).auth == "adc"
        )
    )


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
            SELECT role, enabled, base_url, api_key, model_name, extra_params_json, connection_json
            FROM api_profiles
            WHERE role IN ({placeholders})
            """,
            candidate_roles,
        ).fetchall()

    by_role = {row["role"]: row for row in rows}
    default_extra = (
        _parse_extra_params(by_role["default"]["extra_params_json"]) if "default" in by_role else {}
    )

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
            f"未配置可用的模型（角色 {role}）。请先在设置 → 模型中配置默认模型、接口协议与凭据。"
        )

    role_extra = _parse_extra_params(chosen["extra_params_json"])
    if chosen["role"] == "default":
        # Even when falling back to default connection, apply role-specific extra_params overrides if present
        explicit_role_row = by_role.get(role)
        explicit_role_extra = (
            _parse_extra_params(explicit_role_row["extra_params_json"]) if explicit_role_row else {}
        )
        merged_extra = _merge_extra_params(default_extra, explicit_role_extra)
    else:
        merged_extra = _merge_extra_params(default_extra, role_extra)

    return ResolvedProfile(
        role=chosen["role"],
        base_url=chosen["base_url"].strip(),
        api_key=chosen["api_key"].strip(),
        model_name=chosen["model_name"].strip(),
        extra_params=merged_extra,
        connection=Connection.model_validate_json(chosen["connection_json"]),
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


def _build_client(profile, *, streaming=False):
    return adapter(profile).build(profile, streaming=streaming)


async def _attempt(role, profile, messages, stream, sampling, temperature, failed=None, *, report=None):
    async with model_request(role, profile, stream, _build_client) as (client, call):
        call.failover_from = failed
        iterator = adapter(profile).events(
            client,
            profile,
            messages,
            call=call,
            stream=stream,
            sampling_overrides=sampling,
            temperature=temperature,
        )
        async with aclosing(iterator):
            async for event in iterator:
                kind, value = event
                if kind == "content" and value and call.first_text_ms is None:
                    call.first_text_ms = call.elapsed()
                if kind == "finish":
                    call.status = value
                yield event
        if report is not None:
            report.update(protocol=call.protocol, model=call.model)
            if call.model_version:
                report["modelVersion"] = call.model_version


def _route_id(p):
    return p.connection.identity(), p.base_url, p.api_key, p.model_name


def _pause(exc):
    from datetime import datetime, timezone
    from email.utils import parsedate_to_datetime

    raw = getattr(exc, "retry_after", None) or getattr(
        getattr(exc, "response", None), "headers", {}
    ).get("retry-after")
    if not raw:
        return 30
    try:
        return max(1, min(86400, int(raw)))
    except (ValueError, TypeError):
        try:
            return max(
                1, min(86400, (parsedate_to_datetime(raw) - datetime.now(timezone.utc)).total_seconds())
            )
        except (TypeError, ValueError, OverflowError):
            return 30


async def _events(role, profile, messages, stream, sampling=None, temperature=None, *, report=None):
    """One opt-in alternate before any output. Never join two generations."""
    runtime = current_runtime()
    target = profile.connection.fallback_role
    backup = None
    if target and target != profile.role:
        try:
            other = resolve_profile(target)
            if other.role == target and _route_id(other) != _route_id(profile):
                backup = replace(other, output=profile.output)
        except LLMConfigError:
            pass

    def cooling(p):
        return runtime and runtime.cooldowns.get(_route_id(p), 0) > time.monotonic()

    emitted = False
    if not cooling(profile):
        try:
            async with aclosing(
                _attempt(role, profile, messages, stream, sampling, temperature, report=report)
            ) as it:
                async for event in it:
                    emitted = True
                    yield event
            return
        except (ProviderError, APIStatusError, APIConnectionError) as exc:
            code = getattr(exc, "status_code", 503)
            if code not in (408, 429, 500, 502, 503, 504, 529):
                raise
            if runtime and code in (429, 529):
                runtime.cooldowns[_route_id(profile)] = time.monotonic() + _pause(exc)
            if emitted or not backup or cooling(backup):
                raise
    if not backup or cooling(backup):
        raise ProviderError(429)
    use_stream = stream and backup.extra_params.get("stream_enabled", True) is not False
    try:
        async with aclosing(
            _attempt(role, backup, messages, use_stream, sampling, temperature, profile.role, report=report)
        ) as it:
            async for event in it:
                yield event
    except (ProviderError, APIStatusError) as exc:
        if runtime and exc.status_code in (429, 529):
            runtime.cooldowns[_route_id(backup)] = time.monotonic() + _pause(exc)
        raise


async def stream_chat_events(
    role: AgentRole,
    messages: list[dict[str, str]],
    *,
    sampling_overrides: dict[str, Any] | None = None,
) -> AsyncIterator[tuple[str, str]]:
    """
    Stream typed events from the selected provider:
      - ("reasoning", text): model internal thinking/reasoning token delta
      - ("content", text): visible assistant output token delta
      - ("finish", reason): stream finish_reason (e.g. stop / length / content_filter)
    Transparently uses non-streaming mode when `stream_enabled` is false.
    """
    profile = resolve_profile(role)
    use_stream = profile.extra_params.get("stream_enabled", True) is not False
    async with aclosing(_events(role, profile, messages, use_stream, sampling_overrides)) as iterator:
        async for event in iterator:
            yield event


async def stream_chat_completion(
    role: AgentRole,
    messages: list[dict[str, str]],
    *,
    sampling_overrides: dict[str, Any] | None = None,
) -> AsyncIterator[str]:
    """Stream visible content text deltas from the selected provider."""
    async with aclosing(
        stream_chat_events(role, messages, sampling_overrides=sampling_overrides)
    ) as events:
        async for kind, text in events:
            if kind == "content" and text:
                yield text


async def chat_completion(
    role: AgentRole,
    messages: list[dict[str, str]],
    *,
    temperature: float | None = None,
    output: str | None = None,
) -> str:
    """Non-streaming completion used by State Clerk, Lore Parser, Critique, and World Director."""
    profile = replace(resolve_profile(role), output=output)
    chunks = []
    finish = None
    async for kind, value in _events(role, profile, messages, False, temperature=temperature):
        if kind == "content":
            chunks.append(value)
        if kind == "finish":
            finish = value
    if finish != "stop":
        raise RuntimeError("模型响应未正常完成，已丢弃不完整结果")
    return "".join(chunks)


async def probe(role, *, routed=False):
    """Single-role tests require an exact endpoint. Joint tests follow normal role routing."""
    profile = resolve_profile(role)
    if not routed and profile.role != role:
        raise LLMConfigError("请先配置并启用该角色")
    stream = (
        role in ("narrator", "default") and profile.extra_params.get("stream_enabled", True) is not False
    )
    seen = False
    reason = None
    report = {}
    if routed:
        messages = [{"role": "user", "content": '只回复 JSON {"ok":true}'}]
        if role == "state_clerk":
            profile = replace(profile, output="probe")
        events = _events(role, profile, messages, stream, report=report)
    else:
        messages = [{"role": "user", "content": "Reply with OK."}]
        events = _attempt(role, profile, messages, stream, None, None, report=report)
    async for kind, value in events:
        if kind == "content" and value.strip():
            seen = True
        if kind == "finish":
            reason = value
    if not seen or reason != "stop":
        raise ValueError("生成未完成")
    return report

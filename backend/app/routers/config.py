from __future__ import annotations

import json
from fastapi import APIRouter, HTTPException
from app.services.model_runtime import current_runtime
from openai import AsyncOpenAI

from app.db import db_session
from app.schemas.config import (
    ApiProfileItem,
    ApiProfilesResponse,
    ApiProfilesUpdateRequest,
    FetchModelsRequest,
    FetchModelsResponse,
)

router = APIRouter(prefix="/api/config", tags=["config"])

ROLE_ORDER = {"default": 0, "narrator": 1, "state_clerk": 2, "world_director": 3, "danmaku": 4}


@router.get("/api-profiles", response_model=ApiProfilesResponse)
def get_api_profiles() -> ApiProfilesResponse:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT role, enabled, base_url, api_key, model_name, extra_params_json
            FROM api_profiles
            """
        ).fetchall()

    profiles: list[ApiProfileItem] = []
    for row in rows:
        try:
            extra_params = json.loads(row["extra_params_json"] or "{}")
            if not isinstance(extra_params, dict):
                extra_params = {}
        except json.JSONDecodeError:
            extra_params = {}

        profiles.append(
            ApiProfileItem(
                role=row["role"],
                enabled=bool(row["enabled"]),
                base_url=row["base_url"],
                has_api_key=bool(row["api_key"]),
                model_name=row["model_name"],
                extra_params=extra_params,
            )
        )

    profiles.sort(key=lambda item: ROLE_ORDER.get(item.role, 99))
    return ApiProfilesResponse(profiles=profiles)


@router.put("/api-profiles", response_model=ApiProfilesResponse)
async def update_api_profiles(payload: ApiProfilesUpdateRequest) -> ApiProfilesResponse:
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        for item in payload.profiles:
            key = "" if item.clear_api_key else item.api_key.strip()
            if not key and not item.clear_api_key:
                existing = conn.execute("SELECT base_url,api_key FROM api_profiles WHERE role=?", (item.role,)).fetchone()
                if existing and existing["api_key"]:
                    if existing["base_url"].rstrip("/") != item.base_url.strip().rstrip("/"):
                        raise HTTPException(400, "更改服务地址时请重新填写密钥或选择清除已存密钥。")
                    key = existing["api_key"]
            enabled_val = 1 if (item.role == "default" or item.enabled) else 0
            conn.execute(
                """
                INSERT INTO api_profiles (role, enabled, base_url, api_key, model_name, extra_params_json)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(role) DO UPDATE SET
                    enabled = excluded.enabled,
                    base_url = excluded.base_url,
                    api_key = excluded.api_key,
                    model_name = excluded.model_name,
                    extra_params_json = excluded.extra_params_json
                """,
                (
                    item.role,
                    enabled_val,
                    item.base_url.strip(),
                    key,
                    item.model_name.strip(),
                    json.dumps(item.extra_params, ensure_ascii=False),
                ),
            )

    if runtime := current_runtime():
        await runtime.invalidate()
    return get_api_profiles()


@router.get("/model-usage")
async def model_usage():
    runtime = current_runtime()
    return runtime.stats() if runtime else {"clients": 0, "calls": []}


@router.post("/models", response_model=FetchModelsResponse)
async def fetch_available_models(payload: FetchModelsRequest) -> FetchModelsResponse:
    """Proxy `/models` for any OpenAI-compatible provider to populate the model selector dropdown."""
    base_url = payload.base_url.strip()
    api_key = payload.api_key.strip()

    if not api_key and payload.role and payload.use_saved_key:
        with db_session() as conn:
            row = conn.execute(
                "SELECT base_url, api_key FROM api_profiles WHERE role = ?",
                (payload.role,),
            ).fetchone()
            if row and (not base_url or row["base_url"].rstrip("/") == base_url.rstrip("/")):
                base_url = str(row["base_url"] or "").strip()
                api_key = str(row["api_key"] or "").strip()

    if not api_key and not base_url:
        return FetchModelsResponse(models=[], error="请先填写 Base URL 或 API Key")

    # Allow local endpoints (e.g. Ollama / LM Studio) without real API key
    effective_key = api_key or "sk-local-placeholder"
    effective_url = base_url.rstrip("/") if base_url else None

    try:
        async with AsyncOpenAI(
            api_key=effective_key,
            base_url=effective_url,
            timeout=12.0,
        ) as client:
            resp = await client.models.list()
        model_ids: list[str] = []
        seen: set[str] = set()
        for m in resp.data:
            mid = str(getattr(m, "id", "") or "").strip()
            if mid and mid not in seen:
                seen.add(mid)
                model_ids.append(mid)
        model_ids.sort(key=lambda s: s.lower())
        if not model_ids:
            return FetchModelsResponse(models=[], error="接口返回了空的模型列表，可手动输入模型名")
        return FetchModelsResponse(models=model_ids, error=None)
    except Exception as exc:
        msg = str(exc).replace(effective_key, "***")
        if len(msg) > 160:
            msg = msg[:160] + "..."
        return FetchModelsResponse(
            models=[],
            error=f"读取模型列表失败（该接口可能不支持 /models 或凭证无效，可直接手动填写）：{msg}",
        )

@router.post("/test-generation")
async def test_generation():
    """Exercise both role routes without sending a player's data."""
    from app.services.llm_router import chat_completion, stream_chat_events

    messages = [{"role": "user", "content": '只回复 JSON {"ok":true}'}]
    stage = "叙事"
    try:
        text, finish = "", None
        async for kind, value in stream_chat_events("narrator", messages):
            if kind == "content":
                text += value
            elif kind == "finish":
                finish = value
        if not text.strip() or finish != "stop":
            raise ValueError
        stage = "结算"
        reply = await chat_completion("state_clerk", messages)
        if not reply.strip():
            raise ValueError
    except Exception as exc:
        raise HTTPException(400, f"{stage}测试未通过，请检查模型、密钥、服务地址与流式设置。") from exc
    return {"ok": True}

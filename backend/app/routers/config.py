from __future__ import annotations

import json
from fastapi import APIRouter, HTTPException
from app.services.model_runtime import current_runtime
from openai import AsyncOpenAI

from app.db import db_session
from app.schemas.config import (
    AgentRole,
    Connection,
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
            SELECT role, enabled, base_url, api_key, model_name, extra_params_json, connection_json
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
                connection=json.loads(row["connection_json"]),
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
                existing = conn.execute(
                    "SELECT base_url,api_key,connection_json FROM api_profiles WHERE role=?",
                    (item.role,),
                ).fetchone()
                if existing and existing["api_key"]:
                    if (
                        existing["base_url"].rstrip("/") != item.base_url.strip().rstrip("/")
                        or Connection.model_validate_json(existing["connection_json"]).identity()
                        != item.connection.identity()
                    ):
                        raise HTTPException(400, "更改服务地址时请重新填写密钥或选择清除已存密钥。")
                    key = existing["api_key"]
            try:
                item.connection.validate_target(item.base_url.strip(), key)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            enabled_val = 1 if (item.role == "default" or item.enabled) else 0
            conn.execute(
                """
                INSERT INTO api_profiles (role, enabled, base_url, api_key, model_name, extra_params_json, connection_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(role) DO UPDATE SET
                    enabled = excluded.enabled,
                    base_url = excluded.base_url,
                    api_key = excluded.api_key,
                    model_name = excluded.model_name,
                    connection_json = excluded.connection_json,
                    extra_params_json = excluded.extra_params_json
                """,
                (
                    item.role,
                    enabled_val,
                    item.base_url.strip(),
                    key,
                    item.model_name.strip(),
                    json.dumps(item.extra_params, ensure_ascii=False),
                    item.connection.model_dump_json(),
                ),
            )

        if payload.save_as is not None:
            name = payload.save_as.strip()
            if not name or conn.execute("SELECT 1 FROM model_presets WHERE name=?", (name,)).fetchone():
                raise HTTPException(409, "方案名不能为空或重复")
            rows = conn.execute(
                "SELECT role,enabled,base_url,api_key,model_name,extra_params_json,connection_json FROM api_profiles"
            )
            conn.execute(
                "INSERT INTO model_presets(name,profiles_json) VALUES(?,?)",
                (name, json.dumps([dict(r) for r in rows], ensure_ascii=False)),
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
    """Read model choices on demand without sending a generation request."""
    vertex = payload.connection.protocol == "vertex"
    if vertex and payload.connection.auth in ("relay_key", "relay_bearer"):
        return FetchModelsResponse(error="Vertex 中转请按服务商提供的模型 ID 选择或手填")
    base_url = payload.base_url.strip()
    try:
        payload.connection.validate_target(base_url, payload.api_key.strip())
    except ValueError:
        return FetchModelsResponse(error="地址或凭据格式错误，请检查设置")
    api_key = payload.api_key.strip()

    adc = vertex and payload.connection.auth == "adc"
    if not adc and not api_key and payload.role and payload.use_saved_key:
        with db_session() as conn:
            row = conn.execute(
                "SELECT base_url, api_key, connection_json FROM api_profiles WHERE role = ?",
                (payload.role,),
            ).fetchone()
            if (
                row
                and Connection.model_validate_json(row["connection_json"]).identity()
                == payload.connection.identity()
                and (not base_url or row["base_url"].rstrip("/") == base_url.rstrip("/"))
            ):
                base_url = str(row["base_url"] or "").strip()
                api_key = str(row["api_key"] or "").strip()

    if vertex:
        from app.services.providers.google_native import list_vertex_models

        if not adc and not api_key:
            return FetchModelsResponse(error="请先配置 Vertex 鉴权，或直接选择常用模型")
        try:
            payload.connection.validate_target(base_url, api_key)
            ids = await list_vertex_models(payload.model_copy(update={"api_key": api_key}))
            return FetchModelsResponse(
                models=ids, error=None if ids else "目录未返回 Gemini 文本模型，可选择常用模型或手填"
            )
        except Exception:
            return FetchModelsResponse(error="读取 Vertex 目录失败，请检查区域与访问权限，或选择常用模型、手填 ID")

    if not api_key and not base_url:
        return FetchModelsResponse(models=[], error="请先填写 Base URL 或 API Key")

    if payload.connection.protocol != "openai":
        import httpx
        from app.services.providers import google_native, anthropic

        try:
            payload.connection.validate_target(base_url, api_key)
            if not api_key:
                raise ValueError()
            async with httpx.AsyncClient(timeout=12) as client:
                provider = anthropic if payload.connection.protocol == "anthropic" else google_native
                ids = await provider.list_models(client, base_url, api_key)
            return FetchModelsResponse(models=ids, error=None if ids else "没有可用模型，请手动填写")
        except Exception:
            return FetchModelsResponse(error="读取原生模型列表失败，请检查凭据与地址或手动填写")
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
    except Exception:
        return FetchModelsResponse(
            models=[],
            error="读取模型列表失败，请检查 /models 支持情况、地址与凭证，或直接手动填写",
        )


@router.post("/test-generation")
async def test_generation():
    """Exercise both role routes without sending a player's data."""
    from app.services.llm_router import probe

    stage = "叙事"
    try:
        narrator = await probe("narrator", routed=True)
        stage = "结算"
        state_clerk = await probe("state_clerk", routed=True)
    except Exception as exc:
        raise HTTPException(400, f"{stage}测试未通过，请检查模型、密钥、服务地址与流式设置。") from exc
    return {"ok": True, "narrator": narrator, "state_clerk": state_clerk}


@router.get("/model-presets")
def list_model_presets():
    with db_session() as conn:
        return [dict(row) for row in conn.execute("SELECT id,name FROM model_presets ORDER BY id DESC")]


@router.post("/model-presets/{pid}/apply")
async def apply_model_preset(pid: int):
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT profiles_json FROM model_presets WHERE id=?", (pid,)).fetchone()
        if not row:
            raise HTTPException(404, "方案不存在")
        for item in json.loads(row[0]):
            conn.execute(
                """UPDATE api_profiles SET enabled=:enabled,base_url=:base_url,api_key=:api_key,
                model_name=:model_name,extra_params_json=:extra_params_json,connection_json=:connection_json
                WHERE role=:role""",
                item,
            )
    if runtime := current_runtime():
        await runtime.invalidate()
    return get_api_profiles()


@router.delete("/model-presets/{pid}")
def delete_model_preset(pid: int):
    with db_session() as conn:
        if not conn.execute("DELETE FROM model_presets WHERE id=?", (pid,)).rowcount:
            raise HTTPException(404, "方案不存在")
    return {"deleted": True}


@router.post("/test-role/{role}")
async def test_role(role: AgentRole):
    """Test exactly the selected connection, without automatic substitution."""
    from app.services.llm_router import probe
    from app.services.providers.native import ProviderError
    from openai import APIStatusError

    try:
        return await probe(role)
    except ProviderError as exc:
        raise HTTPException(400, str(exc)) from exc
    except APIStatusError as exc:
        raise HTTPException(400, str(ProviderError(exc.status_code))) from exc
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(
            400, "模型测试未通过，请检查是否已启用、模型 ID、凭据及响应结束标记"
        ) from exc
    except Exception as exc:
        raise HTTPException(400, "连接失败，请检查网络与服务地址") from exc

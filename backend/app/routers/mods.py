from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.db import db_session
from app.mods.registry import (
    get_mod,
    get_soft_conflict_warnings,
    list_manifests,
    merge_douluo_overrides,
    normalize_all_mod_states,
    seed_mod_initial_records,
    validate_mod_combination,
)
from app.services.save_state import load_save_full_state, persist_character
from app.schemas.character import CharacterCreatePayload
from app.schemas.game import SaveFullStateResponse
from app.schemas.mod import (
    ModActionRequest,
    ModManifest,
    ModStateUpdateRequest,
    ModToggleRequest,
)
from app.services.state_validator import normalize_douluo_state

router = APIRouter(tags=["mods"])


class ModActionResponse(SaveFullStateResponse):
    warnings: list[str] = Field(default_factory=list)


@router.get("/api/mods", response_model=list[ModManifest])
def get_available_mods() -> list[ModManifest]:
    """List all auto-discovered built-in and custom-installed MOD manifests."""
    return list_manifests()


@router.post("/api/saves/{save_id}/mods/enable", response_model=ModActionResponse)
def enable_mod_for_save(save_id: int, payload: ModToggleRequest) -> ModActionResponse:
    mod = get_mod(payload.mod_id)
    if mod is None:
        raise HTTPException(status_code=404, detail=f"未找到 MOD：{payload.mod_id}")

    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        full_state = load_save_full_state(conn, save_id)
        enabled = list(full_state.save.enabled_mods)
        if payload.mod_id in enabled:
            return ModActionResponse(
                save=full_state.save,
                character=full_state.character,
                npcs=full_state.npcs,
                warnings=[f"MOD「{mod.manifest.name}」已处于启用状态。"],
            )

        next_enabled = [*enabled, payload.mod_id]
        errors = validate_mod_combination(next_enabled)
        if errors:
            raise HTTPException(status_code=400, detail="；".join(errors))

        char = CharacterCreatePayload.model_validate(
            full_state.character.model_dump(exclude={"id", "save_id"})
        )
        for key in next_enabled:
            addon = get_mod(key)
            if addon and addon.manifest.era_scope and full_state.save.era not in addon.manifest.era_scope:
                raise HTTPException(409, f"{key} 不适用当前时代")
        init_state = (
            payload.initial_state
            if isinstance(payload.initial_state, dict)
            else char.mod_states.get(payload.mod_id) or mod.default_state()
        )
        char, norm_state, notices = mod.on_enable(char, mod.upgrade(init_state), full_state.save.era)
        char.mod_states[payload.mod_id] = mod.current_state(norm_state)
        char.mod_states = normalize_all_mod_states(next_enabled, char.mod_states, char)

        override = merge_douluo_overrides(next_enabled, char, char.mod_states)
        if char.enable_douluo:
            char.douluo_state = normalize_douluo_state(char.douluo_state, override)
        char.mod_states = normalize_all_mod_states(next_enabled, char.mod_states, char)

        persist_character(conn, save_id, char)

        new_pov = full_state.save.narrative_pov
        new_style = full_state.save.writing_style
        if payload.apply_recommended_settings:
            if mod.manifest.recommended_pov:
                new_pov = mod.manifest.recommended_pov
            if mod.manifest.recommended_writing_style:
                new_style = mod.manifest.recommended_writing_style

        conn.execute(
            """
            UPDATE saves
            SET enabled_mods_json = ?, narrative_pov = ?, writing_style = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (json.dumps(next_enabled, ensure_ascii=False), new_pov, new_style, save_id),
        )

        seed_mod_initial_records(
            conn,
            save_id=save_id,
            era=full_state.save.era,
            mod_id=payload.mod_id,
            current_date=full_state.save.current_date,
            current_location=full_state.save.current_location,
            mod_state=char.mod_states.get(payload.mod_id),
        )

        refreshed = load_save_full_state(conn, save_id)

    soft_warnings = get_soft_conflict_warnings(next_enabled)
    all_notices = [*(notices or [f"已挂载 MOD「{mod.manifest.name}」。"]), *soft_warnings]

    return ModActionResponse(
        save=refreshed.save,
        character=refreshed.character,
        npcs=refreshed.npcs,
        warnings=all_notices,
    )


@router.post("/api/saves/{save_id}/mods/disable", response_model=ModActionResponse)
def disable_mod_for_save(save_id: int, payload: ModToggleRequest) -> ModActionResponse:
    mod = get_mod(payload.mod_id)
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        full_state = load_save_full_state(conn, save_id)
        enabled = list(full_state.save.enabled_mods)
        if payload.mod_id not in enabled:
            return ModActionResponse(
                save=full_state.save,
                character=full_state.character,
                npcs=full_state.npcs,
                warnings=[],
            )

        next_enabled = [m for m in enabled if m != payload.mod_id]
        for other in next_enabled:
            dep = get_mod(other)
            if dep and payload.mod_id in dep.manifest.requires:
                raise HTTPException(409, "请先停用 " + other)
        char = CharacterCreatePayload.model_validate(
            full_state.character.model_dump(exclude={"id", "save_id"})
        )
        notices: list[str] = []
        if mod is not None:
            char, notices = mod.on_disable(char, char.mod_states.get(payload.mod_id) or {})

        override = merge_douluo_overrides(next_enabled, char, char.mod_states)
        if char.enable_douluo:
            char.douluo_state = normalize_douluo_state(char.douluo_state, override)

        persist_character(conn, save_id, char)
        conn.execute(
            "UPDATE saves SET enabled_mods_json = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (json.dumps(next_enabled, ensure_ascii=False), save_id),
        )
        refreshed = load_save_full_state(conn, save_id)

    return ModActionResponse(
        save=refreshed.save,
        character=refreshed.character,
        npcs=refreshed.npcs,
        warnings=notices or [f"已卸载 MOD「{mod.manifest.name if mod else payload.mod_id}」（原有 MOD 数据已保留以便重挂）。"],
    )


@router.patch("/api/saves/{save_id}/mods/{mod_id}/state", response_model=SaveFullStateResponse)
def update_mod_state(
    save_id: int,
    mod_id: str,
    payload: ModStateUpdateRequest,
) -> SaveFullStateResponse:
    mod = get_mod(mod_id)
    if mod is None:
        raise HTTPException(status_code=404, detail=f"未找到 MOD：{mod_id}")

    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        full_state = load_save_full_state(conn, save_id)
        char = CharacterCreatePayload.model_validate(
            full_state.character.model_dump(exclude={"id", "save_id"})
        )
        char.mod_states[mod_id] = mod.prepare_state(payload.state, char)
        override = merge_douluo_overrides(full_state.save.enabled_mods, char, char.mod_states)
        if char.enable_douluo:
            char.douluo_state = normalize_douluo_state(char.douluo_state, override)
        char.mod_states = normalize_all_mod_states(full_state.save.enabled_mods, char.mod_states, char)
        persist_character(conn, save_id, char)
        return load_save_full_state(conn, save_id)


@router.post("/api/saves/{save_id}/mods/{mod_id}/action", response_model=ModActionResponse)
def execute_mod_action(
    save_id: int,
    mod_id: str,
    payload: ModActionRequest,
) -> ModActionResponse:
    mod = get_mod(mod_id)
    if mod is None:
        raise HTTPException(status_code=404, detail=f"未找到 MOD：{mod_id}")

    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        full_state = load_save_full_state(conn, save_id)
        if mod_id not in full_state.save.enabled_mods:
            raise HTTPException(status_code=400, detail=f"当前存档未启用 MOD「{mod.manifest.name}」")

        char = CharacterCreatePayload.model_validate(
            full_state.character.model_dump(exclude={"id", "save_id"})
        )
        cur_state = char.mod_states.get(mod_id) or mod.default_state()
        try:
            from app.mods.rules import RulePack
            if isinstance(mod, RulePack):
                if payload.payload.get("seq") != cur_state.get("_seq",0):
                    raise HTTPException(409,"操作已结算，请刷新")
                char,next_state,warnings = mod.resolve(payload.action,cur_state,char,full_state)
            else:
                char, next_state, warnings = mod.handle_action(payload.action, payload.payload, char, cur_state)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        char.mod_states[mod_id] = mod.current_state(next_state)
        override = merge_douluo_overrides(full_state.save.enabled_mods, char, char.mod_states)
        if char.enable_douluo:
            char.douluo_state = normalize_douluo_state(char.douluo_state, override)
        char.mod_states = normalize_all_mod_states(full_state.save.enabled_mods, char.mod_states, char)
        persist_character(conn, save_id, char)
        refreshed = load_save_full_state(conn, save_id)

    return ModActionResponse(
        save=refreshed.save,
        character=refreshed.character,
        npcs=refreshed.npcs,
        warnings=warnings,
    )

@router.get("/api/extensions/{mid}/{revision}/cover.png")
def cover(mid: str, revision: str):
    from app.mods import loader
    from fastapi import Response

    with loader.lock:
        p = loader.current.packages.get(mid)
        if not p or p.revision != revision:
            raise HTTPException(404)
        file = p.path / "cover.png"
        if file.is_symlink() or not file.is_file() or file.stat().st_size > 1024**2 or loader.digest(p.path)!=revision:
            raise HTTPException(404)
        data = file.read_bytes()
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise HTTPException(404)
        return Response(data, media_type="image/png", headers={"X-Content-Type-Options":"nosniff"})

@router.get("/api/extensions/{mid}/{revision}/frontend/{name}")
def frontend_file(mid: str, revision: str, name: str):
    from app.mods import loader
    from fastapi import Response

    with loader.lock:
        p = loader.current.packages.get(mid)
        if not (p and p.instance and p.trusted and p.kind == "code"
                and p.revision == revision and name in ("index.js","style.css")):
            raise HTTPException(404, "扩展资源不可用")
        path = p.path / "frontend" / name
        if not path.is_file() or loader.digest(p.path) != revision:
            raise HTTPException(409, "扩展已变化，请重新扫描")
        return Response(path.read_bytes(), media_type="text/javascript" if name.endswith(".js") else "text/css",
                        headers={"X-Content-Type-Options":"nosniff","Cache-Control":"no-store"})

@router.get("/api/extensions/{mid}/{revision}/query/{name}")
def query_package(mid: str, revision: str, name: str, request: Request):
    obj=get_mod(mid)
    if not obj or obj.manifest.revision != revision:
        raise HTTPException(404, "扩展不可用或已更新")
    try:
        return obj.query(name,dict(request.query_params))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(409, f"扩展 {mid} 查询失败") from exc

@router.post("/api/saves/{save_id}/mods/{mid}/forget")
def forget(save_id:int,mid:str,confirm:str):
    if confirm!=mid:raise HTTPException(400,"请确认清理对象")
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        state=load_save_full_state(conn,save_id)
        if mid in state.save.enabled_mods:raise HTTPException(409,"请先停用")
        row=conn.execute("SELECT mod_states_json FROM characters WHERE save_id=?",(save_id,)).fetchone()
        states=json.loads(row[0])
        states.pop(mid,None)
        conn.execute("UPDATE characters SET mod_states_json=? WHERE save_id=?",(json.dumps(states,ensure_ascii=False),save_id))
        return {"cleared":mid}

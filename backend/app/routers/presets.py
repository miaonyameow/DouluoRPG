from __future__ import annotations

import json
import sqlite3

from fastapi import APIRouter, HTTPException, Query, Response

from app.db import db_session
from app.schemas.preset import (
    ParseSTPresetRequest,
    ParseSTPresetResponse,
    PresetCreateRequest,
    PresetPromptItem,
    PresetResponse,
    PresetSamplingParams,
    PresetUpdateRequest,
)
from app.services.preset_parser import parse_sillytavern_preset

router = APIRouter(prefix="/api/presets", tags=["presets"])


def _row_to_preset(row: sqlite3.Row) -> PresetResponse:
    try:
        sampling = PresetSamplingParams.model_validate(json.loads(row["sampling_params_json"] or "{}"))
    except Exception:
        sampling = PresetSamplingParams()
    try:
        raw_prompts = json.loads(row["prompts_json"] or "[]")
        prompts = [PresetPromptItem.model_validate(p) for p in raw_prompts if isinstance(p, dict)]
    except Exception:
        prompts = []
    return PresetResponse(
        id=int(row["id"]),
        name=row["name"],
        sampling_params=sampling,
        prompts=prompts,
        is_active=bool(row["is_active"]),
        created_at=str(row["created_at"]),
    )


@router.post("/parse-st", response_model=ParseSTPresetResponse)
def parse_st_preset(payload: ParseSTPresetRequest) -> ParseSTPresetResponse:
    return parse_sillytavern_preset(payload.raw_json, name_hint=payload.name)


@router.get("", response_model=list[PresetResponse])
def list_presets() -> list[PresetResponse]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM presets ORDER BY is_active DESC, id DESC"
        ).fetchall()
    return [_row_to_preset(r) for r in rows]


@router.post("", response_model=PresetResponse, status_code=201)
def create_preset(payload: PresetCreateRequest) -> PresetResponse:
    with db_session() as conn:
        if payload.is_active:
            conn.execute("UPDATE presets SET is_active = 0")
        ordered_prompts = [
            p.model_copy(update={"injection_order": idx}).model_dump()
            for idx, p in enumerate(payload.prompts)
        ]
        cur = conn.execute(
            """
            INSERT INTO presets (name, sampling_params_json, prompts_json, is_active)
            VALUES (?, ?, ?, ?)
            """,
            (
                payload.name.strip(),
                payload.sampling_params.model_dump_json(),
                json.dumps(ordered_prompts, ensure_ascii=False),
                1 if payload.is_active else 0,
            ),
        )
        row = conn.execute("SELECT * FROM presets WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _row_to_preset(row)


@router.put("/{preset_id}", response_model=PresetResponse)
def update_preset(preset_id: int, payload: PresetUpdateRequest) -> PresetResponse:
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM presets WHERE id = ?", (preset_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="预设不存在")

        if payload.is_active is True:
            conn.execute("UPDATE presets SET is_active = 0")

        new_name = payload.name.strip() if payload.name is not None else existing["name"]
        new_sampling = (
            payload.sampling_params.model_dump_json()
            if payload.sampling_params is not None
            else existing["sampling_params_json"]
        )
        if payload.prompts is not None:
            ordered = [
                p.model_copy(update={"injection_order": idx}).model_dump()
                for idx, p in enumerate(payload.prompts)
            ]
            new_prompts = json.dumps(ordered, ensure_ascii=False)
        else:
            new_prompts = existing["prompts_json"]

        new_active = (
            (1 if payload.is_active else 0)
            if payload.is_active is not None
            else int(existing["is_active"])
        )

        conn.execute(
            """
            UPDATE presets
            SET name = ?, sampling_params_json = ?, prompts_json = ?, is_active = ?
            WHERE id = ?
            """,
            (new_name, new_sampling, new_prompts, new_active, preset_id),
        )
        row = conn.execute("SELECT * FROM presets WHERE id = ?", (preset_id,)).fetchone()
    return _row_to_preset(row)


@router.post("/{preset_id}/activate", response_model=PresetResponse)
def activate_preset(
    preset_id: int,
    save_id: int | None = Query(default=None),
) -> PresetResponse:
    """Activate a preset globally (and optionally bind to a specific save)."""
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM presets WHERE id = ?", (preset_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="预设不存在")
        conn.execute("UPDATE presets SET is_active = 0")
        conn.execute("UPDATE presets SET is_active = 1 WHERE id = ?", (preset_id,))
        if save_id is not None:
            conn.execute(
                "UPDATE saves SET active_preset_id = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (preset_id, save_id),
            )
        row = conn.execute("SELECT * FROM presets WHERE id = ?", (preset_id,)).fetchone()
    return _row_to_preset(row)


@router.post("/deactivate-all", status_code=200)
def deactivate_all_presets(save_id: int | None = Query(default=None)) -> dict[str, bool]:
    with db_session() as conn:
        conn.execute("UPDATE presets SET is_active = 0")
        if save_id is not None:
            conn.execute(
                "UPDATE saves SET active_preset_id = NULL, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (save_id,),
            )
    return {"deactivated": True}


@router.delete("/{preset_id}", status_code=204)
def delete_preset(preset_id: int) -> Response:
    with db_session() as conn:
        conn.execute("UPDATE saves SET active_preset_id = NULL WHERE active_preset_id = ?", (preset_id,))
        cur = conn.execute("DELETE FROM presets WHERE id = ?", (preset_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="预设不存在")
    return Response(status_code=204)

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Response

from app.db import db_session
from app.schemas.game import (
    MemoryCompactResponse,
    MemoryCreateRequest,
    MemoryItemResponse,
    MemorySource,
    MemoryUpdateRequest,
)
from app.services.events import event_info
from app.services.context_recall import memory_sources
from app.services.memory_service import VISIBLE_MEMORY, compact_stm_to_ltm, row_to_memory

router = APIRouter(prefix="/api/saves", tags=["memories"])


@router.get("/{save_id}/memories", response_model=list[MemoryItemResponse])
def list_memories(
    save_id: int,
    memory_type: str | None = Query(default=None, description="STM | LTM | HEM"),
) -> list[MemoryItemResponse]:
    with db_session() as conn:
        exists = conn.execute("SELECT 1 FROM saves WHERE id = ?", (save_id,)).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail="存档不存在")
        kind = (memory_type or "").upper()
        rows = conn.execute(
            f"""
            SELECT * FROM memory_summaries
            WHERE save_id=? AND {VISIBLE_MEMORY} AND (? IS NULL OR memory_type=?)
            ORDER BY CASE memory_type WHEN 'HEM' THEN 0 WHEN 'LTM' THEN 1 ELSE 2 END,
                     start_turn ASC, id ASC
            """,
            (save_id, kind if kind in ("STM", "LTM", "HEM") else None, kind),
        ).fetchall()
    return [row_to_memory(r) for r in rows]


@router.post("/{save_id}/memories", response_model=MemoryItemResponse, status_code=201)
def create_memory(save_id: int, payload: MemoryCreateRequest) -> MemoryItemResponse:
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        save_row = conn.execute('SELECT current_turn, "current_date", current_location FROM saves WHERE id = ?', (save_id,)).fetchone()
        if save_row is None:
            raise HTTPException(status_code=404, detail="存档不存在")
        st = payload.start_turn if payload.start_turn > 0 else int(save_row["current_turn"])
        et = payload.end_turn if payload.end_turn >= st else st
        cur = conn.execute(
            """
            INSERT INTO memory_summaries (
                save_id, start_turn, end_turn, summary_text, memory_type, event_date, location, event_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                save_id,
                st,
                et,
                payload.summary_text.strip(),
                payload.memory_type,
                payload.event_date.strip() or str(save_row["current_date"] or ""),
                payload.location.strip() or str(save_row["current_location"] or ""),
                payload.event.model_dump_json(),
            ),
        )
        row = conn.execute("SELECT * FROM memory_summaries WHERE id = ?", (cur.lastrowid,)).fetchone()
    return row_to_memory(row)


@router.put("/{save_id}/memories/{memory_id}", response_model=MemoryItemResponse)
def update_memory(
    save_id: int,
    memory_id: int,
    payload: MemoryUpdateRequest,
) -> MemoryItemResponse:
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            f"SELECT * FROM memory_summaries WHERE id = ? AND save_id = ? AND {VISIBLE_MEMORY}",
            (memory_id, save_id),
        ).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="记忆条目不存在")

        new_type = payload.memory_type if payload.memory_type is not None else existing["memory_type"]
        new_date = payload.event_date.strip() if payload.event_date is not None else existing["event_date"]
        new_loc = payload.location.strip() if payload.location is not None else existing["location"]
        new_text = payload.summary_text.strip() if payload.summary_text is not None else existing["summary_text"]

        info = event_info(existing)
        was_pending = info.pending
        if payload.event:
            info = info.model_copy(update=payload.event.model_dump(exclude_unset=True))
        changed = new_text != existing["summary_text"] or new_date != existing["event_date"] or new_loc != existing["location"]
        if new_type == "HEM":
            info.pending = info.resolved = False
        elif info.pending:
            info.resolved = False
        elif was_pending:
            info.resolved = True
        if changed:
            info.from_turn = False
        if not changed and new_type == existing["memory_type"] and info == event_info(existing):
            return row_to_memory(existing)
        conn.execute(
            """UPDATE memory_summaries SET source_json=?, memory_type=?, event_date=?, location=?,
               summary_text=?, event_json=?, updated_at=CURRENT_TIMESTAMP WHERE id=? AND save_id=?""",
            ("[]" if changed else existing["source_json"], new_type, new_date, new_loc,
             new_text, info.model_dump_json(), memory_id, save_id),
        )
        row = conn.execute("SELECT * FROM memory_summaries WHERE id = ?", (memory_id,)).fetchone()
    return row_to_memory(row)


@router.delete("/{save_id}/memories/{memory_id}", status_code=204)
def delete_memory(save_id: int, memory_id: int) -> Response:
    with db_session() as conn:
        cur = conn.execute(
            f"DELETE FROM memory_summaries WHERE id = ? AND save_id = ? AND {VISIBLE_MEMORY}",
            (memory_id, save_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="记忆条目不存在")
    return Response(status_code=204)


@router.post("/{save_id}/memories/compact", response_model=MemoryCompactResponse)
async def trigger_compact_memories(
    save_id: int,
    force: bool = Query(default=False, description="设为 true 时即使未满 7 条也立即归约"),
) -> MemoryCompactResponse:
    with db_session() as conn:
        exists = conn.execute("SELECT 1 FROM saves WHERE id = ?", (save_id,)).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail="存档不存在")
    return await compact_stm_to_ltm(save_id, force=force, allow_fallback=True)


@router.get("/{save_id}/memories/{memory_id}/sources", response_model=list[MemorySource])
def get_memory_sources(save_id: int, memory_id: int) -> list[MemorySource]:
    with db_session() as conn:
        row = conn.execute(
            f"""SELECT memory_type, source_json FROM memory_summaries
                WHERE save_id=? AND id=? AND memory_type='LTM' AND {VISIBLE_MEMORY}""",
            (save_id, memory_id),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "长期记忆不存在")
        return [MemorySource.model_validate(source) for source in memory_sources(row)]

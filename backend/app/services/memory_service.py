from __future__ import annotations

import json
import sqlite3

from app.services.events import combine, event_info
from app.services import settlement_jobs
from app.services.revision import revision, begin_checked
from app.db import db_session
from app.schemas.game import MemoryCompactResponse, MemoryItemResponse, MemoryType
from app.services.llm_router import chat_completion

STM_COMPACT_THRESHOLD = 7


# Historical saves link butterfly facts to HEMs by the identical world_truth text.
# Keep the raw row for the narrator and SL, filter it before any player-facing use.
VISIBLE_MEMORY = """
    NOT (memory_type='HEM' AND start_turn=0 AND
         (event_json LIKE '%"mod_internal":true%' OR internal_mod_fact(summary_text)))
    AND NOT (memory_type='HEM' AND EXISTS (
        SELECT 1 FROM butterfly_logs b JOIN saves s ON s.id=b.save_id
        WHERE b.save_id=memory_summaries.save_id AND s.fog_of_war=1
          AND b.known_by_player=0 AND b.world_truth=memory_summaries.summary_text
    ))
"""


def row_to_memory(row: sqlite3.Row) -> MemoryItemResponse:
    mtype_raw = str(row["memory_type"] or "LTM").upper()
    mtype: MemoryType = mtype_raw if mtype_raw in ("STM", "LTM", "HEM") else "LTM"  # type: ignore[assignment]
    return MemoryItemResponse(
        event=event_info(row),
        has_sources=mtype == 'LTM' and bool(row['source_json'] and row['source_json'] != '[]'),
        id=int(row["id"]),
        save_id=int(row["save_id"]),
        start_turn=int(row["start_turn"]),
        end_turn=int(row["end_turn"]),
        memory_type=mtype,
        event_date=str(row["event_date"] or ""),
        location=str(row["location"] or ""),
        summary_text=str(row["summary_text"] or ""),
        updated_at=str(row["updated_at"] or ""),
    )


def _fallback_merge_stms(stms: list[MemoryItemResponse]) -> str:
    """Deterministic fallback summary if LLM compaction fails or no API key is configured."""
    # Date and place already live on the entry and every source note.
    return "\n".join(item.summary_text for item in stms)


async def compact_stm_to_ltm(
    save_id: int,
    *,
    force: bool = False,
    allow_fallback: bool = True,
    limit: int = STM_COMPACT_THRESHOLD,
    job_id: int | None = None,
) -> MemoryCompactResponse:
    """Archive one contiguous scene without merging different knowledge scopes."""
    with db_session() as conn:
        expected = revision(conn, save_id)
        stm_rows = conn.execute(
            """
            SELECT * FROM memory_summaries
            WHERE save_id = ? AND memory_type = 'STM'
            ORDER BY start_turn ASC, id ASC
            """,
            (save_id,),
        ).fetchall()

    stms = [row_to_memory(r) for r in stm_rows]
    if not force and len(stms) < STM_COMPACT_THRESHOLD:
        return MemoryCompactResponse(
            compacted=False,
            compacted_stm_count=0,
            created_ltm=None,
            remaining_stm_count=len(stms),
            detail=f"当前短期记忆 STM 为 {len(stms)}/{STM_COMPACT_THRESHOLD} 条，尚未达到自动归约阈值。",
        )

    if len(stms) == 0:
        return MemoryCompactResponse(
            compacted=False,
            compacted_stm_count=0,
            created_ltm=None,
            remaining_stm_count=0,
            detail="暂无可归约的短期记忆 STM。",
        )

    batch = []
    for item in stms[:limit]:
        if batch and (item.location != batch[0].location or
                      set(item.event.known_by) != set(batch[0].event.known_by)
                      or item.event.pending or batch[0].event.pending):
            break
        batch.append(item)
    if len(batch) == 1:
        with db_session() as conn:
            begin_checked(conn, save_id, expected)
            settlement_jobs.guard(conn, save_id, job_id, "compact")
            conn.execute("UPDATE memory_summaries SET memory_type='LTM' WHERE save_id=? AND id=?",
                         (save_id, batch[0].id))
            row = conn.execute("SELECT * FROM memory_summaries WHERE id=?", (batch[0].id,)).fetchone()
            settlement_jobs.advance(conn, save_id, job_id, "compact")
        return MemoryCompactResponse(compacted=True, compacted_stm_count=1, created_ltm=row_to_memory(row),
                                     remaining_stm_count=len(stms)-1, detail="事件已归档")
    info = combine([m.event for m in batch])
    bullet_lines = [
        f"- 回合#{m.start_turn}（{m.event_date or '未知日期'} @ {m.location or '未知地点'}）：{m.summary_text}"
        for m in batch
    ]

    summary_text = ""
    used_fallback = len(batch) < STM_COMPACT_THRESHOLD
    try:
        # Short scenes need no extra call. Keep the clerk's exact words.
        raw = _fallback_merge_stms(batch) if len(batch) < STM_COMPACT_THRESHOLD else await chat_completion(
            "world_director",
            [
                {
                    "role": "system",
                    "content": (
                        "你是《斗罗大陆》AI 跑团的【长期记忆归约引擎】。\n"
                        "请将以下多条短期回合纪要（STM）压缩合并为 1 条结构紧凑、客观准确的长期前情提要（LTM）。\n"
                        "要求：\n"
                        "1. 字数严格控制在 140–240 字之间；\n"
                        "2. 保留关键人物名、地点迁移、重要收获（魂环/物品/关系变化）与未完结悬念；\n"
                        "3. 只输出纯文本纪要本身，不要标题、不要 JSON、不要多余解释。"
                    ),
                },
                {"role": "user", "content": "\n".join(bullet_lines)},
            ],
            temperature=0.25,
        )
        summary_text = raw.strip()
    except Exception:
        if not allow_fallback:
            raise
        summary_text = _fallback_merge_stms(batch)
        used_fallback = True

    if not summary_text:
        summary_text = _fallback_merge_stms(batch)
        used_fallback = True

    start_turn = min(m.start_turn for m in batch)
    end_turn = max(m.end_turn for m in batch)
    event_date = batch[-1].event_date or batch[0].event_date
    location = batch[-1].location or batch[0].location
    batch_ids = [m.id for m in batch]

    with db_session() as conn:
        begin_checked(conn, save_id, expected)
        settlement_jobs.guard(conn, save_id, job_id, "compact")
        cur = conn.execute(
            """
            INSERT INTO memory_summaries (
                save_id, start_turn, end_turn, summary_text, memory_type, event_date, location, event_json, source_json
            ) VALUES (?, ?, ?, ?, 'LTM', ?, ?, ?, ?)
            """,
            (save_id, start_turn, end_turn, summary_text, event_date, location, info.model_dump_json(),
             json.dumps([m.model_dump(include={"start_turn", "end_turn", "summary_text", "location", "event_date"})
                         for m in batch], ensure_ascii=False)),
        )
        ltm_id = int(cur.lastrowid)
        placeholders = ",".join("?" for _ in batch_ids)
        conn.execute(
            f"DELETE FROM memory_summaries WHERE id IN ({placeholders})",
            batch_ids,
        )
        ltm_row = conn.execute("SELECT * FROM memory_summaries WHERE id = ?", (ltm_id,)).fetchone()
        remaining = conn.execute(
            "SELECT COUNT(*) FROM memory_summaries WHERE save_id = ? AND memory_type = 'STM'",
            (save_id,),
        ).fetchone()[0]
        settlement_jobs.advance(conn, save_id, job_id, "compact")

    created = row_to_memory(ltm_row)
    return MemoryCompactResponse(
        compacted=True,
        compacted_stm_count=len(batch),
        created_ltm=created,
        remaining_stm_count=int(remaining),
        detail=(
            f"已在本地归档 {len(batch)} 条纪要。"
            if used_fallback
            else f"已归档 {len(batch)} 条纪要。"
        ),
    )

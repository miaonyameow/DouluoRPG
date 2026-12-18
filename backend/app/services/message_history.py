"""Message history, pagination and snapshot availability."""
from __future__ import annotations

import sqlite3

from app.schemas.game import DanmakuBundle, MessageResponse
from app.services.save_state import _safe_json_loads


def load_save_messages_list(conn: sqlite3.Connection, save_id: int, *, limit: int | None = None,
                            before_id: int | None = None, message_id: int | None = None) -> list[MessageResponse]:
    where = ["save_id = ?"]
    args = [save_id]
    if before_id is not None:
        where.append("id < ?")
        args.append(before_id)
    if message_id is not None:
        where.append("id = ?")
        args.append(message_id)
    log_column = "cot_log" if limit is None else "'' AS cot_log"
    args.append(limit if limit is not None else -1)
    rows = conn.execute(
        f"""
        SELECT id, save_id, turn_index, role, content, choices_json, journal_json, favorite_text,
               state_status, {log_column}, LENGTH(cot_log) AS cot_length, danmaku_json, created_at,
               (state_status='done' AND LENGTH(state_snapshot_json)>4) AS has_snapshot,
               (LENGTH(opening_snapshot_json)>4 OR EXISTS (
                   SELECT 1 FROM messages u WHERE u.save_id=messages.save_id
                   AND u.turn_index=messages.turn_index AND u.role='user'
                   AND LENGTH(u.state_snapshot_json)>4
               ) OR (turn_index=1 AND state_status!='done' AND LENGTH(state_snapshot_json)>4)) AS can_rewrite
        FROM messages
        WHERE {" AND ".join(where)}
        ORDER BY id DESC LIMIT ?
        """,
        args,
    ).fetchall()

    result: list[MessageResponse] = []
    for row in reversed(rows):
        choices = _safe_json_loads(row["choices_json"], [])
        if not isinstance(choices, list):
            choices = []

        danmaku_obj: DanmakuBundle | None = None
        raw_dm = _safe_json_loads(row["danmaku_json"], None)
        if isinstance(raw_dm, dict) and raw_dm.get("comments"):
            try:
                danmaku_obj = DanmakuBundle.model_validate(raw_dm)
            except Exception:
                danmaku_obj = None

        result.append(
            MessageResponse(
                id=row["id"],
                save_id=row["save_id"],
                turn_index=row["turn_index"],
                role=row["role"],
                content=row["content"],
                choices=[str(c) for c in choices],
                favorite_text=row["favorite_text"],
                journal=_safe_json_loads(row["journal_json"], []),
                state_status=row["state_status"],
                has_snapshot=bool(row["has_snapshot"]),
                can_rewrite=bool(row["can_rewrite"]),
                cot_log=row["cot_log"] or "",
                cot_length=row["cot_length"] or 0,
                danmaku=danmaku_obj,
                created_at=row["created_at"],
            )
        )
    return result

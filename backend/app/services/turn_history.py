"""Shared validation and transactional restoration for SL, replay and critique."""
from __future__ import annotations

import json
import sqlite3
import zlib
from dataclasses import dataclass

from fastapi import HTTPException

from app.services.snapshot_restore import restore_snapshot_to_db
from app.services.snapshot_service import decode_v2_snapshot, is_v2_snapshot


@dataclass
class Rewind:
    turn: int
    user_text: str | None
    deleted_messages: int
    deleted_memories: int


def _snapshot(raw: str, turn: int, save_id: int) -> dict:
    try:
        envelope = json.loads(raw)
        if not isinstance(envelope, dict) or not envelope:
            raise ValueError
        if is_v2_snapshot(envelope):
            data = decode_v2_snapshot(envelope)
            state = data["saves"]
            if data.get("source_save_id", save_id) != save_id:
                raise ValueError
            if not isinstance(data.get("director_outline"), (dict, type(None))):
                raise ValueError
            required = ["memory_summaries", "butterfly_logs", "upcoming_forecasts", "worldbook_entries"]
            required.append("world_events" if "world_events" in data else "world_events_diff")
        else:
            if "_v" in envelope:
                raise ValueError
            data = envelope
            state = data["save"]
            required = []
        if not isinstance(state, dict) or state.get("id", save_id) != save_id:
            raise ValueError
        if int(state["current_turn"]) != turn or "current_date" not in state:
            raise ValueError
        character = data["character"]
        if not isinstance(character, dict) or not character.get("name") or character.get("save_id", save_id) != save_id:
            raise ValueError
        for key in ["npcs", *required]:
            if not isinstance(data[key], list) or any(not isinstance(row, dict) or not row for row in data[key]):
                raise ValueError
        return envelope
    except (KeyError, TypeError, ValueError, zlib.error) as exc:
        raise HTTPException(409, "快照已过期、损坏或与目标回合不符，已保留原剧情。可选择下回合纠偏。") from exc


def rewind(conn: sqlite3.Connection, save_id: int, target: int, *, before: bool) -> Rewind:
    """Caller owns a write transaction. Never substitute a post-turn state for a missing start."""
    if before and target < 1:
        raise HTTPException(400, "请指定有效回合")
    turn = target - 1 if before else target
    user_text = None
    if before or turn == 0:
        row = conn.execute(
            """SELECT role,content,state_snapshot_json,opening_snapshot_json,state_status FROM messages
               WHERE save_id=? AND turn_index=? ORDER BY id LIMIT 1""",
            (save_id, turn + 1),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "找不到该回合")
        if row["role"] == "user":
            user_text = row["content"]
            raw = row["state_snapshot_json"]
        elif turn == 0:
            raw = row["opening_snapshot_json"]
            # Before v0.0.5 unsettled openings still carried their initial state.
            if raw == "{}" and row["state_status"] != "done":
                raw = row["state_snapshot_json"]
        else:
            raise HTTPException(409, "缺少该回合的行动记录，无法重写")
    else:
        row = conn.execute(
            """SELECT state_snapshot_json,state_status FROM messages
               WHERE save_id=? AND turn_index=? AND role='assistant' ORDER BY id DESC LIMIT 1""",
            (save_id, turn),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "找不到该回合")
        if row["state_status"] != "done":
            raise HTTPException(409, "该回合未结算，不能恢复回合末状态")
        raw = row["state_snapshot_json"]

    snapshot = _snapshot(raw, turn, save_id)

    def count_memories() -> int:
        return conn.execute("SELECT COUNT(*) FROM memory_summaries WHERE save_id=?", (save_id,)).fetchone()[0]

    original = count_memories()
    try:
        restore_snapshot_to_db(conn, save_id, snapshot, turn)
    except (sqlite3.IntegrityError, ValueError, TypeError, KeyError) as exc:
        raise HTTPException(409, "快照无法完整恢复，已取消本次操作") from exc
    conn.execute("DELETE FROM pending_checks WHERE save_id=? AND turn>?",(save_id,turn))
    deleted = conn.execute("DELETE FROM messages WHERE save_id=? AND turn_index>?", (save_id, turn)).rowcount
    return Rewind(turn, user_text, deleted, max(0, original - count_memories()))


def check_head(conn: sqlite3.Connection, save_id: int, msg_id: int) -> None:
    head = conn.execute(
        """SELECT m.id FROM messages m JOIN saves s ON s.id=m.save_id
           WHERE m.save_id=? AND m.role='assistant' AND m.turn_index=s.current_turn
           ORDER BY m.id DESC LIMIT 1""", (save_id,),
    ).fetchone()
    if not head or head[0] != msg_id:
        raise HTTPException(409, "该消息已不是当前回合，无法修改存档。")

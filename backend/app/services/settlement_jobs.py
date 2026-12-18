"""A single recoverable queue per save. Advance it in the same transaction as each effect."""
import json
import sqlite3

from fastapi import HTTPException

from app.services.revision import revision


def pending(conn: sqlite3.Connection, sid: int) -> sqlite3.Row | None:
    return conn.execute("""
        SELECT j.*, m.turn_index FROM settlement_jobs j JOIN messages m ON j.message_id=m.id
        JOIN saves s ON s.id=j.save_id AND s.current_turn=m.turn_index AND s.revision=j.expected
        WHERE j.save_id=? AND m.save_id=s.id AND m.state_status='done'
    """, (sid,)).fetchone()


def enqueue(conn, sid: int, mid: int, stages: list[dict]) -> None:
    conn.execute("DELETE FROM settlement_jobs WHERE save_id=?", (sid,))
    if stages:
        conn.execute("INSERT INTO settlement_jobs VALUES(?,?,?,?)",
                     (sid, mid, revision(conn, sid), json.dumps(stages, ensure_ascii=False)))


def guard(conn, sid: int, mid: int | None, stage: str) -> None:
    if mid is None:
        return
    job = pending(conn, sid)
    if not job or job["message_id"] != mid or json.loads(job["stages"])[0]["kind"] != stage:
        raise HTTPException(409, "存档或任务进度已变更，已停止补办。")


def advance(conn, sid: int, mid: int | None, stage: str) -> None:
    if mid is None:
        return
    row = conn.execute("SELECT stages FROM settlement_jobs WHERE save_id=? AND message_id=?", (sid, mid)).fetchone()
    stages = json.loads(row[0]) if row else []
    if not stages or stages[0]["kind"] != stage:
        raise HTTPException(409, "任务已失效")
    enqueue(conn, sid, mid, stages[1:])

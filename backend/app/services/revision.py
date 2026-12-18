"""Short, save-local compare-and-write transactions for asynchronous model results."""
import sqlite3

from fastapi import HTTPException


def revision(conn: sqlite3.Connection, save_id: int) -> int:
    row = conn.execute("SELECT revision FROM saves WHERE id=?", (save_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "存档不存在")
    return row[0]


def begin_checked(conn: sqlite3.Connection, save_id: int, expected: int) -> None:
    conn.execute("BEGIN IMMEDIATE")
    if revision(conn, save_id) != expected:
        raise HTTPException(409, "存档在生成期间已变更，已丢弃过期结果，请刷新后重试。")

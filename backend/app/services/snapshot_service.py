from __future__ import annotations

import base64
import json
import sqlite3
import zlib
from typing import Any

SL_SNAPSHOT_RETENTION_TURNS = 15

# Mutable world/game-state columns on `saves` (excludes UI/model preferences so SL does not undo settings)
SAVE_STATE_COLUMNS: tuple[str, ...] = (
    "current_date",
    "time_of_day",
    "season",
    "weather",
    "current_location",
    "scene_summary",
    "quests_json",
    "nearby_locations_json",
    "faction_dynamics_json",
    "rumors_json",
    "living_json",
    "news_queue_json",
    "enabled_mods_json",
    "pending_critique_directive",
    "divine_watch_json",
    "current_turn",
)


def _table_columns(conn: sqlite3.Connection, table: str) -> list[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return [str(r["name"]) for r in rows]


def _dump_rows(
    conn: sqlite3.Connection,
    table: str,
    save_id: int,
    *,
    exclude: set[str] | None = None,
    order_by: str = "id ASC",
) -> list[dict[str, Any]]:
    excl = exclude or {"save_id"}
    cols = [c for c in _table_columns(conn, table) if c not in excl]
    if not cols:
        return []
    col_sql = ", ".join(f'"{c}"' for c in cols)
    rows = conn.execute(
        f"SELECT {col_sql} FROM {table} WHERE save_id = ? ORDER BY {order_by}",
        (save_id,),
    ).fetchall()
    return [{c: r[c] for c in cols} for r in rows]


def _replace_rows(
    conn: sqlite3.Connection,
    table: str,
    save_id: int,
    items: list[dict[str, Any]],
    *,
    exclude: set[str] | None = None,
) -> None:
    excl = exclude or {"save_id"}
    valid_cols = set(_table_columns(conn, table)) - excl
    # Pre-0.0.5 v2 snapshots omitted row IDs. Reuse an existing ID only for
    # an unambiguous exact match, so a critique cannot edit an unrelated memory.
    if table in ("memory_summaries", "worldbook_entries") and any("id" not in x for x in items):
        old = _dump_rows(conn, table, save_id)
        for item in items:
            matches = [x for x in old if all(x.get(k) == v for k, v in item.items())]
            if len(matches) == 1:
                item["id"] = matches[0]["id"]
                old.remove(matches[0])
    conn.execute(f"DELETE FROM {table} WHERE save_id = ?", (save_id,))
    for item in items:
        if not isinstance(item, dict):
            continue
        cols = [c for c in item.keys() if c in valid_cols]
        if not cols:
            continue
        col_sql = ", ".join(['"save_id"', *(f'"{c}"' for c in cols)])
        placeholders = ", ".join(["?"] * (len(cols) + 1))
        values = [save_id, *(item[c] for c in cols)]
        conn.execute(f"INSERT INTO {table} ({col_sql}) VALUES ({placeholders})", values)


def capture_full_snapshot_envelope(conn: sqlite3.Connection, save_id: int) -> dict[str, Any]:
    """
    Capture a zlib-compressed full-table snapshot of ALL mutable state for `save_id`:
      - saves (game-state columns incl. rumors_json & divine_watch_json)
      - characters
      - npcs
      - memory_summaries (STM, LTM, HEM)
      - world_events (including MOD edits to canon fields)
      - butterfly_logs
      - upcoming_forecasts
      - director_outlines
      - worldbook_entries (save-scoped only)
    Stored as valid JSON `{"_v": 2, "z": "<base64-zlib>"}`.
    """
    available = set(_table_columns(conn, "saves"))
    save_cols = [c for c in SAVE_STATE_COLUMNS if c in available]
    save_col_sql = ", ".join(f'"{c}"' for c in save_cols)
    save_row = conn.execute(
        f"SELECT {save_col_sql} FROM saves WHERE id = ?",
        (save_id,),
    ).fetchone()
    save_state = {c: save_row[c] for c in save_cols} if save_row is not None else {}

    char_rows = _dump_rows(conn, "characters", save_id, exclude={"id", "save_id"})
    char_state = char_rows[0] if char_rows else None

    outline_rows = _dump_rows(conn, "director_outlines", save_id, exclude={"id", "save_id", "updated_at"})
    outline_state = outline_rows[0] if outline_rows else None

    payload = {
        "source_save_id": save_id,
        "saves": save_state,
        "character": char_state,
        "npcs": _dump_rows(conn, "npcs", save_id),
        "memory_summaries": _dump_rows(conn, "memory_summaries", save_id),
        "world_events": _dump_rows(conn, "world_events", save_id),
        "butterfly_logs": _dump_rows(conn, "butterfly_logs", save_id),
        "upcoming_forecasts": _dump_rows(conn, "upcoming_forecasts", save_id),
        "director_outline": outline_state,
        "worldbook_entries": _dump_rows(conn, "worldbook_entries", save_id),
    }

    return encode_v2_snapshot(payload)


def encode_v2_snapshot(payload: dict[str, Any]) -> dict[str, Any]:
    raw_bytes = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    compressed = zlib.compress(raw_bytes, level=6)
    encoded = base64.b64encode(compressed).decode("ascii")
    return {"_v": 2, "z": encoded}


def is_v2_snapshot(snapshot: dict[str, Any]) -> bool:
    return isinstance(snapshot, dict) and snapshot.get("_v") == 2 and isinstance(snapshot.get("z"), str)


def decode_v2_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    raw_bytes = zlib.decompress(base64.b64decode(str(snapshot["z"])))
    decoded = json.loads(raw_bytes.decode("utf-8"))
    if not isinstance(decoded, dict):
        raise ValueError("Invalid v2 snapshot payload")
    return decoded


def restore_v2_snapshot(
    conn: sqlite3.Connection,
    save_id: int,
    snapshot: dict[str, Any],
    restored_turn: int,
) -> None:
    """Restore captured tables, accepting older v2 event diffs and rows without IDs."""
    data = decode_v2_snapshot(snapshot)

    # 1. saves
    save_state = data.get("saves")
    if isinstance(save_state, dict) and save_state:
        save_state = {"news_queue_json": "[]", "living_json":"{}", **save_state}
        valid_save_cols = set(_table_columns(conn, "saves")) & set(SAVE_STATE_COLUMNS)
        cols = [c for c in save_state.keys() if c in valid_save_cols and c != "current_turn"]
        set_clauses = [f'"{c}" = ?' for c in cols]
        set_clauses.extend(['"current_turn" = ?', "updated_at = CURRENT_TIMESTAMP"])
        values = [save_state[c] for c in cols] + [restored_turn, save_id]
        conn.execute(f"UPDATE saves SET {', '.join(set_clauses)} WHERE id = ?", values)
    else:
        conn.execute(
            "UPDATE saves SET current_turn = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (restored_turn, save_id),
        )

    # 2. characters
    char_state = data.get("character")
    if isinstance(char_state, dict) and char_state:
        valid_char_cols = set(_table_columns(conn, "characters")) - {"id", "save_id"}
        cols = [c for c in char_state.keys() if c in valid_char_cols]
        if cols:
            set_sql = ", ".join(f'"{c}" = ?' for c in cols)
            values = [char_state[c] for c in cols] + [save_id]
            conn.execute(f"UPDATE characters SET {set_sql} WHERE save_id = ?", values)

    # 3. npcs
    npcs_list = data.get("npcs")
    if isinstance(npcs_list, list):
        _replace_rows(conn, "npcs", save_id, npcs_list)

    # 4. memory_summaries (STM + LTM + HEM)
    mems_list = data.get("memory_summaries")
    if isinstance(mems_list, list):
        _replace_rows(conn, "memory_summaries", save_id, mems_list)

    # 5. Restore full events, falling back to status/outcome diffs from older clients.
    ev_diff = data.get("world_events_diff")
    if isinstance(data.get("world_events"), list):
        _replace_rows(conn, "world_events", save_id, data["world_events"])
    elif isinstance(ev_diff, list):
        conn.execute(
            "UPDATE world_events SET status = 'pending', actual_outcome = '' WHERE save_id = ?",
            (save_id,),
        )
        for ev in ev_diff:
            if not isinstance(ev, dict):
                continue
            ek = str(ev.get("event_key") or "").strip()
            title = str(ev.get("title") or "").strip()
            st = str(ev.get("status") or "pending")
            ao = str(ev.get("actual_outcome") or "")
            if ek:
                cur = conn.execute(
                    "UPDATE world_events SET status = ?, actual_outcome = ? WHERE save_id = ? AND event_key = ?",
                    (st, ao, save_id, ek),
                )
                if cur.rowcount > 0:
                    continue
            if title:
                conn.execute(
                    "UPDATE world_events SET status = ?, actual_outcome = ? WHERE save_id = ? AND title = ?",
                    (st, ao, save_id, title),
                )

    # 6. butterfly_logs
    bf_list = data.get("butterfly_logs")
    if isinstance(bf_list, list):
        _replace_rows(conn, "butterfly_logs", save_id, bf_list)

    # 7. upcoming_forecasts
    fc_list = data.get("upcoming_forecasts")
    if isinstance(fc_list, list):
        _replace_rows(conn, "upcoming_forecasts", save_id, fc_list)

    # 8. director_outlines
    outline_state = data.get("director_outline")
    if isinstance(outline_state, dict) and outline_state:
        valid_ol_cols = set(_table_columns(conn, "director_outlines")) - {"id", "save_id", "updated_at"}
        cols = [c for c in outline_state.keys() if c in valid_ol_cols]
        if cols:
            set_sql = ", ".join([*(f'"{c}" = ?' for c in cols), "updated_at = CURRENT_TIMESTAMP"])
            values = [outline_state[c] for c in cols] + [save_id]
            conn.execute(f"UPDATE director_outlines SET {set_sql} WHERE save_id = ?", values)

    # 9. save-scoped worldbook_entries (never touches global save_id IS NULL entries)
    wb_list = data.get("worldbook_entries")
    if isinstance(wb_list, list):
        _replace_rows(conn, "worldbook_entries", save_id, wb_list)


def prune_old_turn_snapshots(
    conn: sqlite3.Connection,
    save_id: int,
    current_turn: int,
    keep_turns: int = SL_SNAPSHOT_RETENTION_TURNS,
) -> int:
    """
    Keep full snapshots only for the latest `keep_turns` turns.
    Older messages keep their dialogue text, choices, and danmaku, but clear `state_snapshot_json`.
    """
    cutoff = int(current_turn) - max(1, int(keep_turns))
    if cutoff <= 0:
        return 0
    cur = conn.execute(
        """
        UPDATE messages
        SET state_snapshot_json = '{}', opening_snapshot_json = '{}'
        WHERE save_id = ? AND turn_index > 0 AND turn_index <= ? AND state_snapshot_json != '{}'
        """,
        (save_id, cutoff),
    )
    return cur.rowcount

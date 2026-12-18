"""Event metadata is optional on legacy rows, older snapshots and older clerk replies."""
from __future__ import annotations

import sqlite3

from app.schemas.game import EventInfo
from app.schemas.character import StateClerkOutput


def event_info(row: sqlite3.Row) -> EventInfo:
    raw = row["event_json"] if "event_json" in row.keys() else None
    if not raw or raw == "{}":
        return EventInfo()
    try:
        return EventInfo.model_validate_json(raw)
    except ValueError:
        return EventInfo()


def _names(raw: object) -> list[str]:
    if not isinstance(raw, list):
        return []
    return list(dict.fromkeys(n.strip()[:48] for n in raw if isinstance(n, str) and n.strip()))[:24]


def from_clerk(out: StateClerkOutput) -> EventInfo:
    raw = out.event
    def text(key: str, limit: int) -> str:
        val = raw.get(key)
        return val.strip()[:limit] if isinstance(val, str) else ""

    return EventInfo(
        from_turn=True, title=text("title", 80), people=_names(raw.get("people")), known_by=_names(raw.get("known_by")),
        important=raw.get("important") is True or out.major_intervention_flag or bool(
            out.add_rings or out.add_soul_bones or out.add_special_talents or
            any(q.status in ("completed", "failed") for q in out.quests_upsert)),
        pending=raw.get("pending") is True, consequence=text("consequence", 300),
    )


def resolve_pending(conn: sqlite3.Connection, save_id: int, proposed: object, offered: set[int]) -> None:
    """Do not accept invented IDs, even if they exist elsewhere in this save."""
    if not isinstance(proposed, list):
        return
    for mid in offered.intersection(v for v in proposed if type(v) is int):
        row = conn.execute("SELECT event_json FROM memory_summaries WHERE save_id=? AND id=? AND memory_type!='HEM'",
                           (save_id, mid)).fetchone()
        if row and (info := event_info(row)).pending:
            info.pending = False
            info.resolved = True
            conn.execute("""UPDATE memory_summaries SET event_json=?, updated_at=CURRENT_TIMESTAMP
                            WHERE save_id=? AND id=?""", (info.model_dump_json(), save_id, mid))


def record_event(conn: sqlite3.Connection, save_id: int, turn: int, out: StateClerkOutput,
                 date: str, location: str, previous_location: str) -> bool:
    """Keep open threads addressable. End a batch before the knowledge scope changes."""
    if not out.stm_summary.strip():
        return False
    info = from_clerk(out)
    previous = conn.execute("""SELECT id,event_json,location FROM memory_summaries
                               WHERE save_id=? AND memory_type='STM' ORDER BY start_turn DESC,id DESC LIMIT 1""",
                            (save_id,)).fetchone()
    split = previous and (set(event_info(previous).known_by) != set(info.known_by)
                          or (previous["location"] and location and location != previous["location"]))
    ended = bool(out.event.get("boundary") == "end" or location != previous_location or out.quests_remove or
                 any(q.status in ("completed", "failed") for q in out.quests_upsert))
    kind = "LTM" if info.pending or (split and ended) else "STM"
    conn.execute("""INSERT INTO memory_summaries
        (save_id,start_turn,end_turn,summary_text,memory_type,event_date,location,event_json)
        VALUES (?,?,?,?,?,?,?,?)""",
        (save_id, turn, turn, out.stm_summary.strip(), kind, date, location, info.model_dump_json()))
    return bool(split or info.pending or ended)


def combine(infos: list[EventInfo]) -> EventInfo:
    primary = next((e for e in reversed(infos) if e.important), infos[-1])
    return EventInfo(
        title=primary.title, from_turn=True,
        people=_names([name for e in infos for name in e.people]),
        known_by=primary.known_by,
        important=any(e.important for e in infos),
        consequence="；".join(dict.fromkeys(e.consequence for e in infos if e.consequence))[:300],
    )


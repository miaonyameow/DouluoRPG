"""Route public reports on the in-game calendar. Hidden causes never enter this queue."""
from __future__ import annotations

import json
import re
import sqlite3

from app.schemas.game import RumorItem
from app.services.npc_mind import Insight, persist, read_mind


from app.services.world_clock import ordinal


def delay(origin: str, destination: str) -> int:
    if origin and origin == destination:
        return 0
    # City/sub-location matching, without assuming a map for custom or MOD locations.
    town = re.match(r"^(.{1,12}?[城村镇])", origin)
    if town and destination.startswith(town.group(1)):
        return 1
    return 3


def distribute(conn: sqlite3.Connection, save_id: int, fresh: list[RumorItem],
               existing: list[dict]) -> tuple[list[dict], int]:
    save = conn.execute("SELECT * FROM saves WHERE id=?", (save_id,)).fetchone()
    date = save["current_date"]
    now = ordinal(date, save["era"])
    queue = json.loads(save["news_queue_json"])
    def key(r):
        return r.get("title"),r.get("source"),r.get("content")
    known={key(r["item"]) for r in queue} | {key(r) for r in existing}
    for item in fresh:
        if key(item.model_dump()) not in known:
            queue.append({"item": item.model_dump(), "calendar": 2, "day": now, "delivered": False, "recipients": []})
            known.add(key(item.model_dump()))
    if not queue:
        return existing, 0
    rows = conn.execute("""SELECT * FROM npcs WHERE save_id=? AND life_status!='dead'
                           AND current_location!=''""", (save_id,)).fetchall()
    minds = {r["id"]: read_mind(r) for r in rows}
    inbox = []
    pending = []
    for record in queue:
        item = record["item"]
        if record.get("calendar") != 2 and record["day"] is not None:
            record.update(calendar=2, day=ordinal(item.get("date"),save["era"]) or now)
        age = now - record["day"] if now is not None and record["day"] is not None else 0
        if age < 0:
            pending.append(record)
            continue
        origin = item["location"]
        if not record["delivered"] and age >= delay(origin, save["current_location"]):
            record["delivered"] = True
            inbox.append({**item, "received_date": date})
        for row in rows:
            if row["id"] in record["recipients"] or age < delay(origin, row["current_location"]):
                continue
            minds[row["id"]].remember(Insight(
                kind="heard", fact=item["content"][:180], source=f"风闻报·{origin}·{item['source']}"[:250],
                date=date, turn=save["current_turn"],
            ))
            record["recipients"].append(row["id"])
        if age < 3:
            pending.append(record)
    for row in rows:
        persist(conn, row, minds[row["id"]])
    raw = json.dumps(pending, ensure_ascii=False)
    if raw != save["news_queue_json"]:
        conn.execute("UPDATE saves SET news_queue_json=? WHERE id=?", (raw, save_id))
    if inbox:
        from app.services.gazette import publish
        publish(conn,save_id,inbox,save["current_location"])
    return (inbox[::-1] + existing)[:6], min(6, len(inbox))

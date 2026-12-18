"""Choice and quest rules, scene changes and isolated director pacing."""
from __future__ import annotations

import json
import logging
import sqlite3

from app.services.director_service import evaluate_turn_pacing
from app.schemas.character import StateClerkOutput
from app.schemas.game import QuestItem, SaveResponse


logger = logging.getLogger(__name__)


def turn_choices(raw: list[str], quests: list[QuestItem]) -> list[str]:
    raw_choices = [c.strip() for c in raw if c and c.strip()]
    ff_choices = [c for c in raw_choices if c.startswith("⏩") or "快进" in c[:6]]
    normal_choices = [c for c in raw_choices if c not in ff_choices][:3]
    if ff_choices:
        ff_item = ff_choices[0]
        if not ff_item.startswith("⏩"):
            ff_item = f"⏩ {ff_item}"
    else:
        active_main = next((q for q in quests if q.status == "active" and q.type == "main"), None)
        ff_item = (
            f"⏩ 快进至推进「{active_main.title[:12]}」关键节点"
            if active_main
            else "⏩ 快进至下一重大剧情节点"
        )
    return [*normal_choices, ff_item]


def merge_quests(quests: list[QuestItem], clerk_out: StateClerkOutput, warnings: list[str]) -> list[dict]:
    existing_quests = [q.model_dump() for q in quests if q.status == "active"]
    if clerk_out.quests_remove:
        remove_set = {x.strip() for x in clerk_out.quests_remove if x.strip()}
        for q in existing_quests:
            if q.get("title") in remove_set or q.get("id") in remove_set:
                warnings.append(f"✓ 任务已归档清除：{q.get('title')}")
        existing_quests = [
            q for q in existing_quests if q.get("title") not in remove_set and q.get("id") not in remove_set
        ]
    if clerk_out.quests_upsert:
        by_title = {q["title"]: idx for idx, q in enumerate(existing_quests)}
        for qp in clerk_out.quests_upsert:
            qdict = qp.model_dump()
            if qdict["status"] in ("completed", "failed"):
                label = "主线" if qdict["type"] == "main" else "支线"
                verb = "完成" if qdict["status"] == "completed" else "结束"
                warnings.append(f"✓ 已{verb}{label}任务：{qdict['title']}")
                if qdict["title"] in by_title:
                    existing_quests.pop(by_title[qdict["title"]])
                    by_title = {q["title"]: idx for idx, q in enumerate(existing_quests)}
                continue
            if not qdict.get("id"):
                qdict["id"] = f"q_{abs(hash(qdict['title'])) % 100000}"
            if qdict["title"] in by_title:
                existing_quests[by_title[qdict["title"]]] = qdict
            else:
                by_title[qdict["title"]] = len(existing_quests)
                existing_quests.append(qdict)
    # Keep only active quests, with main capped at 3 and side capped at 5 as safety rail
    mains = [q for q in existing_quests if q.get("type") == "main"][-3:]
    sides = [q for q in existing_quests if q.get("type") != "main"][-5:]
    return mains + sides


def update_scene(conn: sqlite3.Connection, save_id: int, save: SaveResponse,
                 clerk_out: StateClerkOutput, warnings: list[str]) -> None:
    existing_quests = merge_quests(save.quests, clerk_out, warnings)
    nearby_json = (
        json.dumps([x.model_dump() for x in clerk_out.nearby_locations], ensure_ascii=False)
        if clerk_out.nearby_locations is not None
        else None
    )

    # Update save environment fields, quests, and nearby locations if changed
    # NOTE: Quote `"current_date"` because unquoted `current_date` is SQLite's built-in UTC date keyword!
    next_date = (clerk_out.current_date or "").strip() or None
    conn.execute(
        """
        UPDATE saves
        SET "current_date" = COALESCE(?, saves."current_date"),
            time_of_day = COALESCE(?, time_of_day),
            season = COALESCE(?, season),
            weather = COALESCE(?, weather),
            current_location = COALESCE(?, current_location),
            scene_summary = COALESCE(?, scene_summary),
            quests_json = ?,
            nearby_locations_json = COALESCE(?, nearby_locations_json),
            updated_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """,
        (
            next_date,
            clerk_out.time_of_day,
            clerk_out.season,
            clerk_out.weather,
            clerk_out.current_location,
            clerk_out.scene_summary,
            json.dumps(existing_quests, ensure_ascii=False),
            nearby_json,
            save_id,
        ),
    )


def update_pacing(conn: sqlite3.Connection, save_id: int, turn_index: int, save: SaveResponse,
                  clerk_out: StateClerkOutput, warnings: list[str]) -> None:
    progressed = bool(
        (clerk_out.current_location and clerk_out.current_location != save.current_location)
        or clerk_out.quests_upsert or clerk_out.add_rings or clerk_out.soul_power_delta > 0
        or clerk_out.major_intervention_flag
    )
    conn.execute("SAVEPOINT pacing")
    try:
        if evaluate_turn_pacing(conn, save_id, progressed=progressed):
            warnings.append("幕后导演检测到节奏停滞，已为下一回合准备隐形节奏推进指令。")
    except Exception:
        conn.execute("ROLLBACK TO pacing")
        logger.exception("Pacing unavailable save=%s turn=%s", save_id, turn_index)
        warnings.append("本回合已结算，导演节奏更新失败。")
    finally:
        conn.execute("RELEASE pacing")

"""Explicit causal edges use stable event keys, never inferred order or localized names."""
from __future__ import annotations

import sqlite3

from app.schemas.director import WorldEventItem
from app.services.catalog_service import extract_month_from_date, extract_year_from_date

# Parent arcs can contain scenes before their nominal date. A changed arc interrupts
# its scenes, but an unfinished arc does not prevent those scenes from starting.
REQUIRES = {
    "d1_02_shrek_enrollment": ["d1_01_awakening_noding"],
    "d1_03_eight_spider_lances": ["d1_02_shrek_enrollment"],
    "d1_04_ice_fire_well": ["d1_02_shrek_enrollment"],
    "d1_05_continental_tournament": ["d1_02_shrek_enrollment", "d1_04_ice_fire_well"],
    "d1_06_slaughter_city": ["d1_05_continental_tournament"],
    "d1_07_xiaowu_sacrifice": ["d1_05_continental_tournament"],
    "d1_09_sea_god_island": ["d1_02_shrek_enrollment", "d1_08_tiandou_palace_coup"],
    "d1_10_twin_gods_war": ["d1_09_sea_god_island"],
    "d2_02_shrek_freshman_exam": ["d2_01_tianmeng_electrolux"],
    "d2_03_ice_empress_extreme_north": ["d2_01_tianmeng_electrolux"],
    "d2_04_first_soul_master_tournament": ["d2_02_shrek_freshman_exam"],
    "d2_05_exchange_mingdu_snow_empress": ["d2_04_first_soul_master_tournament"],
    "d2_06_sea_god_fate_and_ruishou": ["d2_02_shrek_freshman_exam"],
    "d2_07_second_tournament_tang_sect": ["d2_04_first_soul_master_tournament", "d2_06_sea_god_fate_and_ruishou"],
    "d2_08_sun_moon_war_spirit_pagoda": ["d2_05_exchange_mingdu_snow_empress", "d2_07_second_tournament_tang_sect"],
    "d3_02_shrek_monster_academy": ["d3_01_tang_wulin_naer"],
    "d3_04_blood_god_legion": ["d3_03_shrek_city_destruction"],
    "d3_05_silver_dragon_joust_and_war": ["d3_02_shrek_monster_academy", "d3_03_shrek_city_destruction"],
    "d3_06_abyss_final_and_ice_seal": ["d3_04_blood_god_legion", "d3_05_silver_dragon_joust_and_war"],
    "d1_m03": ["d1_m01"], "d1_m04": ["d1_m01"], "d1_m07": ["d1_m04"],
    "d1_m10": ["d1_m09"], "d1_m11": ["d1_m09"], "d1_m20": ["d1_m19"],
    "d1_m24": ["d1_m23"], "d1_m26": ["d1_m24"], "d1_m29": ["d1_m28"],
    "d1_m36": ["d1_m34"], "d1_m39": ["d1_m38"], "d1_m40": ["d1_m39"],
    "d1_m44": ["d1_m43"],
    "d2_m02": ["d2_m01"], "d2_m04": ["d2_m03"], "d2_m05": ["d2_m04"],
    "d2_m09": ["d2_m08"], "d2_m13": ["d2_m11"], "d2_m16": ["d2_m15"],
    "d2_m18": ["d2_m16"], "d2_m25": ["d2_m24"], "d2_m28": ["d2_m18"],
    "d3_m05": ["d3_m04"], "d3_m09": ["d3_m08"], "d3_m12": ["d3_m11"],
    "d3_m17": ["d3_m16"], "d3_m21": ["d3_m15"], "d3_m24": ["d3_m23"],
}


def annotate(events: list[WorldEventItem]) -> list[WorldEventItem]:
    by_key = {e.event_key: e for e in events if e.event_key}
    done = set()

    def visit(ev: WorldEventItem) -> None:
        if ev.id in done:
            return
        done.add(ev.id)
        required = REQUIRES.get(ev.event_key, [])
        keys = list(required)
        if ev.parent_event_key:
            keys.append(ev.parent_event_key)
        ev.dependencies = [by_key[k].title if k in by_key else k for k in keys]
        ev.dependency_reason = ""
        ev.dependency_state = "ready"
        if ev.status != "pending":
            ev.dependency_state = "resolved"
            return
        for key in keys:
            prior = by_key.get(key)
            if prior is None:
                ev.dependency_state = "waiting"
                ev.dependency_reason = "缺少前置记录，暂停自动推进"
                continue
            visit(prior)
            # Only a confirmed change demands a new outcome. Grandchildren wait
            # for their own immediate prerequisite instead of all asking for intervention.
            if prior.status in ("diverged", "cancelled"):
                ev.dependency_state = "disrupted"
                ev.dependency_reason = f"《{prior.title}》的前提已变化，需重新推演"
                break
            if (key in required and prior.status == "pending") or prior.dependency_state in ("disrupted", "waiting"):
                ev.dependency_state = "waiting"
                ev.dependency_reason = f"等待《{prior.title}》的前置条件成立"

    for event in events:
        visit(event)
    return events


def resolve_events(conn: sqlite3.Connection, events: list[WorldEventItem], changes: list,
                   date: str, era: str, *, advance: bool) -> list[WorldEventItem]:
    """Apply explicit divergences first, then settle due events in dependency order."""
    by_id = {str(e.id): e for e in events}
    by_title = {e.title: e for e in events}
    requested = {}
    for change in changes:
        if not isinstance(change, dict):
            continue
        ev = (by_id.get(str(change["event_id"])) if change.get("event_id") is not None
              else by_title.get(str(change.get("title"))))
        if not ev or ev.status != "pending":
            continue
        status = change.get("status")
        if status not in ("canon", "diverged", "cancelled"):
            continue
        if ev.id not in requested or requested[ev.id][0] == "canon":
            requested[ev.id] = (status, str(change.get("actual_outcome") or "").strip())

    changed = []
    for ev in events:
        if ev.id in requested and requested[ev.id][0] != "canon":
            ev.status, ev.actual_outcome = requested[ev.id]
            changed.append(ev)

    year = extract_year_from_date(date, era)
    month = extract_month_from_date(date) or 1
    while True:
        annotate(events)
        due = [e for e in events if e.dependency_state == "ready"
               and (advance or e.id in requested) and year and e.event_year
               and (e.event_year, e.event_month or 1) <= (year, month)]
        if not due:
            break
        for ev in due:
            ev.status = "canon"
            outcome = requested.get(ev.id, ("canon", ""))[1]
            ev.actual_outcome = outcome or f"前置成立，按原著发展。{ev.canon_outcome}"
            changed.append(ev)

    conn.executemany("""UPDATE world_events SET status=?, actual_outcome=?
                        WHERE id=? AND save_id=? AND status='pending'""",
                     [(ev.status, ev.actual_outcome, ev.id, ev.save_id) for ev in changed])
    return changed

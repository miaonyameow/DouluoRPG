from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from fastapi import HTTPException

from app.services.context_recall import agent_memories
from app.services.event_causality import annotate, resolve_events
from app.services.npc_mind import apply_social, director_cast, read_mind
from app.services.world_news import distribute, ordinal
from app.services.world_clock import advance, day_number
from app.services import settlement_jobs
from app.services.revision import revision, begin_checked
from app.db import DATA_DIR, db_session
from app.schemas.character import CharacterCreatePayload, DouluoState
from app.schemas.director import (
    ArcBeatItem,
    ButterflyLogItem,
    DirectorOutlineItem,
    DirectorStateResponse,
    NpcMovementSummary,
    UpcomingForecastItem,
    WorldEventItem,
    WorldTickRequest,
    WorldTickResponse,
)
from app.schemas.game import FactionDynamicItem, NpcResponse, RumorItem, WorldPulseResponse
from app.mods.registry import merge_douluo_overrides, run_all_mod_world_ticks
from app.services.catalog_service import (
    ERA_DEFAULT_YEAR,
    extract_month_from_date,
    extract_year_from_date,
)
from app.services.divine_watch_service import evaluate_divine_watch, load_divine_watch_state
from app.services.llm_router import chat_completion
from app.services.lore_db import DEFAULT_LORE_DB_PATH
from app.services.state_validator import (
    advance_cultivation_by_days,
    extract_and_clean_json,
    normalize_douluo_state,
)

SEED_EVENTS_PATH = DATA_DIR / "seed_world_events.json"
SEED_MINOR_EVENTS_PATH = DATA_DIR / "seed_minor_events.json"

DEFAULT_ERA_OUTLINES: dict[str, tuple[str, list[dict[str, str]], list[str]]] = {
    "douluo_1": (
        "初入斗罗·武魂觉醒与宗门暗流",
        [
            {"beat": "稳固第一魂环与初始战力，在诺丁/索托一带立足", "status": "active"},
            {"beat": "介入星斗大森林猎魂或冰火两仪眼机缘争夺", "status": "todo"},
            {"beat": "在全大陆高级魂师学院精英大赛崭露头角", "status": "todo"},
            {"beat": "应对武魂殿扩张与上三宗风云变幻", "status": "todo"},
        ],
        ["武魂殿教皇比比东的统一野心", "天斗宫廷雪清河的真实身份暗线"],
    ),
    "douluo_2": (
        "绝世唐门·魂导崛起与星斗暗潮",
        [
            {"beat": "于史莱克外院或原属三国站稳脚跟，适应魂导器时代", "status": "active"},
            {"beat": "探索星斗大森林或极北之地，谋划核心魂环/机缘", "status": "todo"},
            {"beat": "卷入全大陆魂师大赛与日月帝国明德堂暗战", "status": "todo"},
            {"beat": "直面圣灵教渗透与魂灵纪元变革", "status": "todo"},
        ],
        ["日月帝国对原属三国的军事扩张", "圣灵教潜伏布局与兽神帝天的警惕"],
    ),
    "douluo_3": (
        "龙王传说·斗铠纪元与深渊阴影",
        [
            {"beat": "锤炼武魂、精神力与副职业锻造，备考史莱克", "status": "active"},
            {"beat": "锻造一字/二字斗铠并参与星罗大陆交流历练", "status": "todo"},
            {"beat": "查探传灵塔鹰派与圣灵教密谋，守护史莱克火种", "status": "todo"},
            {"beat": "奔赴极北血神军团直面深渊位面入侵", "status": "todo"},
        ],
        ["银龙王古月娜与魂兽残部的隐秘复苏", "极北深渊通道的位面吞噬危机"],
    ),
}


def _safe_json(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default


def _season_from_month(month: int) -> str:
    if month in (3, 4, 5):
        return "春季"
    if month in (6, 7, 8):
        return "夏季"
    if month in (9, 10, 11):
        return "秋季"
    return "冬季"


MAX_ACTIVE_RUMORS = 6
MAX_RUMOR_AGE_DAYS = 30


def prune_rumors(
    rumors: list[dict[str, Any]],
    current_date: str,
    era: str = "douluo_1",
    *,
    max_items: int = MAX_ACTIVE_RUMORS,
    max_age_days: int = MAX_RUMOR_AGE_DAYS,
) -> list[dict[str, Any]]:
    """Drop expired/duplicate rumors and keep a clean sliding window of the freshest items."""
    cur_ord = ordinal(current_date, era)
    seen: set[str] = set()
    kept: list[dict[str, Any]] = []
    for rm in rumors:
        if not isinstance(rm, dict):
            continue
        title = str(rm.get("title") or "").strip()
        if not title or title in seen:
            continue
        if cur_ord is not None and max_age_days > 0:
            rm_ord = ordinal(str(rm.get("date") or ""), era)
            if rm_ord is not None and (cur_ord - rm_ord) > max_age_days:
                continue
        seen.add(title)
        kept.append(rm)
        if len(kept) >= max_items:
            break
    return kept


def _advance_date_label(current_date: str, days: int, era: str = "douluo_1") -> tuple[str, str | None]:
    """
    Advance a Douluo calendar date label cleanly (`斗罗历XXXX年X月X日`).
    Returns (new_date_label, new_season_or_None).
    """
    if days <= 0:
        return current_date, None

    year = extract_year_from_date(current_date, era) or ERA_DEFAULT_YEAR.get(era, 2637)
    label = advance(current_date, days) or advance(f"斗罗历{year}年6月1日", days)
    return label, _season_from_month(extract_month_from_date(label))


def ensure_save_m5_initialized(
    conn: sqlite3.Connection,
    save_id: int,
    era: str,
    *,
    start_year: int | None = None,
) -> None:
    """
    Idempotently seed BOTH major (`seed_world_events.json`) and minor (`seed_minor_events.json`)
    canon timeline events with exact Douluo calendar years/months, and initial `director_outlines`.
    When `start_year` is provided (mid/late-era start), events strictly prior to `start_year`
    are automatically marked `status = 'canon'`.
    Also seamlessly upgrades older saves that lack minor events or `event_year`.
    """
    existing_rows = conn.execute(
        "SELECT id, title, event_key, event_tier, event_year FROM world_events WHERE save_id = ?",
        (save_id,),
    ).fetchall()
    existing_by_title = {str(r["title"]): r for r in existing_rows}
    existing_by_key = {str(r["event_key"]): r for r in existing_rows if r["event_key"]}

    # 1. Seed or backfill major events
    if SEED_EVENTS_PATH.exists():
        raw_majors = _safe_json(SEED_EVENTS_PATH.read_text(encoding="utf-8"), [])
        if isinstance(raw_majors, list):
            for ev in raw_majors:
                if not isinstance(ev, dict) or ev.get("era") != era:
                    continue
                title = str(ev.get("title") or "").strip()
                ev_key = str(ev.get("event_key") or "").strip()
                ev_year = int(ev["year"]) if ev.get("year") is not None else None
                ev_month = int(ev["month"]) if ev.get("month") is not None else None
                loc = str(ev.get("location") or "").strip()
                ch_s = int(ev["chapter_start_seq"]) if ev.get("chapter_start_seq") is not None else None
                ch_e = int(ev["chapter_end_seq"]) if ev.get("chapter_end_seq") is not None else None

                matched = existing_by_key.get(ev_key) or existing_by_title.get(title)
                if matched is not None:
                    # Backfill V0.0.2 metadata on older saves without touching status
                    if matched["event_year"] is None or not matched["event_key"]:
                        conn.execute(
                            """
                            UPDATE world_events
                            SET event_key = ?, event_tier = 'major', event_year = ?, event_month = ?,
                                scheduled_time = ?, location = ?, chapter_start_seq = ?, chapter_end_seq = ?
                            WHERE id = ?
                            """,
                            (
                                ev_key,
                                ev_year,
                                ev_month,
                                str(ev.get("scheduled_time") or "").strip(),
                                loc,
                                ch_s,
                                ch_e,
                                matched["id"],
                            ),
                        )
                    continue

                is_past = start_year is not None and ev_year is not None and ev_year < start_year
                init_status = "canon" if is_past else "pending"
                init_actual = "（开局年份之前，已按原著既定历史发生）" if is_past else ""
                conn.execute(
                    """
                    INSERT INTO world_events (
                        save_id, era, event_key, event_tier, event_year, event_month,
                        parent_event_key, location, chapter_start_seq, chapter_end_seq,
                        title, scheduled_time, key_actors_json, prerequisites_json,
                        canon_outcome, status, actual_outcome
                    ) VALUES (?, ?, ?, 'major', ?, ?, '', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        save_id,
                        era,
                        ev_key,
                        ev_year,
                        ev_month,
                        loc,
                        ch_s,
                        ch_e,
                        title,
                        str(ev.get("scheduled_time") or "").strip(),
                        json.dumps(ev.get("key_actors") or [], ensure_ascii=False),
                        json.dumps(ev.get("prerequisites") or [], ensure_ascii=False),
                        str(ev.get("canon_outcome") or "").strip(),
                        init_status,
                        init_actual,
                    ),
                )

    # 2. Seed minor events (idempotent for both fresh and upgraded saves)
    if SEED_MINOR_EVENTS_PATH.exists():
        raw_minors = _safe_json(SEED_MINOR_EVENTS_PATH.read_text(encoding="utf-8"), [])
        if isinstance(raw_minors, list):
            for ev in raw_minors:
                if not isinstance(ev, dict) or ev.get("era") != era:
                    continue
                ev_key = str(ev.get("event_key") or "").strip()
                title = str(ev.get("title") or "").strip()
                if ev_key in existing_by_key or title in existing_by_title:
                    continue
                ev_year = int(ev["year"]) if ev.get("year") is not None else None
                ev_month = int(ev["month"]) if ev.get("month") is not None else None
                is_past = start_year is not None and ev_year is not None and ev_year < start_year
                init_status = "canon" if is_past else "pending"
                init_actual = "（开局年份之前，已按原著脉络发生）" if is_past else ""
                conn.execute(
                    """
                    INSERT INTO world_events (
                        save_id, era, event_key, event_tier, event_year, event_month,
                        parent_event_key, location, chapter_start_seq, chapter_end_seq,
                        title, scheduled_time, key_actors_json, prerequisites_json,
                        canon_outcome, status, actual_outcome
                    ) VALUES (?, ?, ?, 'minor', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        save_id,
                        era,
                        ev_key,
                        ev_year,
                        ev_month,
                        str(ev.get("parent_major_key") or "").strip(),
                        str(ev.get("location") or "").strip(),
                        int(ev["chapter_start_seq"]) if ev.get("chapter_start_seq") is not None else None,
                        int(ev["chapter_end_seq"]) if ev.get("chapter_end_seq") is not None else None,
                        title,
                        str(ev.get("scheduled_time") or "").strip(),
                        json.dumps(ev.get("key_actors") or [], ensure_ascii=False),
                        json.dumps(ev.get("prerequisites") or [], ensure_ascii=False),
                        str(ev.get("canon_outcome") or "").strip(),
                        init_status,
                        init_actual,
                    ),
                )

    outline_row = conn.execute(
        "SELECT id FROM director_outlines WHERE save_id = ?",
        (save_id,),
    ).fetchone()
    if outline_row is None:
        arc_title, beats, threads = DEFAULT_ERA_OUTLINES.get(
            era,
            DEFAULT_ERA_OUTLINES["douluo_1"],
        )
        conn.execute(
            """
            INSERT INTO director_outlines (
                save_id, player_goal, current_arc_title,
                arc_beats_json, long_term_threads_json,
                last_director_cue, stagnation_counter
            ) VALUES (?, '', ?, ?, ?, '', 0)
            """,
            (
                save_id,
                arc_title,
                json.dumps(beats, ensure_ascii=False),
                json.dumps(threads, ensure_ascii=False),
            ),
        )


def _row_to_event(row: sqlite3.Row) -> WorldEventItem:
    keys = row.keys()
    return WorldEventItem(
        id=int(row["id"]),
        save_id=int(row["save_id"]),
        era=row["era"],
        event_key=str(row["event_key"] or "") if "event_key" in keys else "",
        event_tier=(row["event_tier"] if "event_tier" in keys and row["event_tier"] in ("major", "minor") else "major"),
        event_year=int(row["event_year"]) if "event_year" in keys and row["event_year"] is not None else None,
        event_month=int(row["event_month"]) if "event_month" in keys and row["event_month"] is not None else None,
        parent_event_key=str(row["parent_event_key"] or "") if "parent_event_key" in keys else "",
        location=str(row["location"] or "") if "location" in keys else "",
        chapter_start_seq=int(row["chapter_start_seq"]) if "chapter_start_seq" in keys and row["chapter_start_seq"] is not None else None,
        chapter_end_seq=int(row["chapter_end_seq"]) if "chapter_end_seq" in keys and row["chapter_end_seq"] is not None else None,
        title=row["title"],
        scheduled_time=row["scheduled_time"],
        key_actors=_safe_json(row["key_actors_json"], []),
        prerequisites=_safe_json(row["prerequisites_json"], []),
        canon_outcome=row["canon_outcome"],
        status=row["status"],
        actual_outcome=row["actual_outcome"] or "",
    )


def _row_to_butterfly(row: sqlite3.Row) -> ButterflyLogItem:
    return ButterflyLogItem(
        id=int(row["id"]),
        save_id=int(row["save_id"]),
        trigger_turn=int(row["trigger_turn"]),
        cause=row["cause"],
        world_truth=row["world_truth"],
        rumor_text=row["rumor_text"] or "",
        known_by_player=bool(row["known_by_player"]),
        created_at=str(row["created_at"] or ""),
    )


def _row_to_forecast(row: sqlite3.Row) -> UpcomingForecastItem:
    return UpcomingForecastItem(
        id=int(row["id"]),
        save_id=int(row["save_id"]),
        expected_date=row["expected_date"],
        location=row["location"],
        title=row["title"],
        spoiler_detail=row["spoiler_detail"],
        revealed=bool(row["revealed"]),
        created_at=str(row["created_at"] or ""),
    )


def _row_to_outline(row: sqlite3.Row) -> DirectorOutlineItem:
    raw_beats = _safe_json(row["arc_beats_json"], [])
    beats = []
    if isinstance(raw_beats, list):
        for b in raw_beats:
            if isinstance(b, dict) and b.get("beat"):
                st = b.get("status", "todo")
                if st not in ("todo", "active", "done", "revised"):
                    st = "todo"
                beats.append(ArcBeatItem(beat=str(b["beat"]), status=st))
            elif isinstance(b, str) and b.strip():
                beats.append(ArcBeatItem(beat=b.strip(), status="todo"))

    raw_threads = _safe_json(row["long_term_threads_json"], [])
    threads = [str(t) for t in raw_threads if str(t).strip()] if isinstance(raw_threads, list) else []

    return DirectorOutlineItem(
        save_id=int(row["save_id"]),
        player_goal=str(row["player_goal"] or ""),
        current_arc_title=str(row["current_arc_title"] or ""),
        arc_beats=beats,
        long_term_threads=threads,
        last_director_cue=str(row["last_director_cue"] or ""),
        stagnation_counter=int(row["stagnation_counter"] or 0),
        updated_at=str(row["updated_at"] or ""),
    )


def get_nearby_timeline_window(
    conn: sqlite3.Connection,
    *,
    save_id: int,
    era: str,
    current_date: str,
    minor_limit: int = 5,
    major_limit: int = 3,
) -> tuple[list[WorldEventItem], list[WorldEventItem]]:
    """
    Fetch pending canon minor events within the current year window (±1 year) and
    the closest upcoming major events so both Narrator and World Director stay grounded
    in canon small plots without hallucinating between major arcs.
    """
    cur_year = extract_year_from_date(current_date, era) or ERA_DEFAULT_YEAR.get(era, 2637)
    ensure_save_m5_initialized(conn, save_id, era, start_year=None)

    rows = conn.execute("""
        SELECT * FROM world_events WHERE save_id=?
        ORDER BY COALESCE(event_year,99999), COALESCE(event_month,1), id
    """, (save_id,)).fetchall()
    events = annotate([_row_to_event(row) for row in rows])
    pending = [e for e in events if e.status == "pending"]
    minor = [e for e in pending if e.event_tier == "minor" and (not e.event_year or e.event_year >= cur_year-1)]
    near = [e for e in minor if not e.event_year or e.event_year <= cur_year+1]
    majors = [e for e in pending if e.event_tier == "major"]
    return (near or minor[:3])[:minor_limit], majors[:major_limit]


def advance_scene_world(conn: sqlite3.Connection, save_id: int, *, date: str, era: str, advance_events: bool) -> None:
    if advance_events:
        rows = conn.execute("SELECT * FROM world_events WHERE save_id=?", (save_id,))
        resolve_events(conn, [_row_to_event(r) for r in rows], [], date, era, advance=True)
    row = conn.execute("SELECT rumors_json,news_queue_json FROM saves WHERE id=?", (save_id,)).fetchone()
    if row["news_queue_json"] != "[]":
        rumors = prune_rumors(_safe_json(row["rumors_json"], []), date, era)
        updated, count = distribute(conn, save_id, [], rumors)
        if count:
            conn.execute("UPDATE saves SET rumors_json=? WHERE id=?", (json.dumps(updated, ensure_ascii=False), save_id))


def _fetch_lore_excerpts_for_events(era: str, events: list[WorldEventItem], max_chars: int = 1200) -> str:
    """Pull short grounded chapter excerpts from douluo_lore.db for nearby canon minor events."""
    if not DEFAULT_LORE_DB_PATH.exists() or not events:
        return ""
    snippets: list[str] = []
    try:
        lconn = sqlite3.connect(f"file:{DEFAULT_LORE_DB_PATH}?mode=ro", uri=True)
        lconn.row_factory = sqlite3.Row
        try:
            for ev in events[:3]:
                if ev.chapter_start_seq is None:
                    continue
                row = lconn.execute(
                    """
                    SELECT ch.seq, ch.title, ch.content
                    FROM chapters ch
                    JOIN books b ON b.id = ch.book_id
                    WHERE b.code = ? AND ch.seq = ?
                    LIMIT 1
                    """,
                    (era, ev.chapter_start_seq),
                ).fetchone()
                if row:
                    txt = str(row["content"] or "").strip().replace("\n", " ")[:320]
                    snippets.append(f"- 【{ev.scheduled_time}·{ev.title}】原著第{row['seq']}章《{row['title']}》节选：{txt}…")
        finally:
            lconn.close()
    except Exception:
        return ""
    joined = "\n".join(snippets)
    return joined[:max_chars]


def load_director_state(conn: sqlite3.Connection, save_id: int) -> DirectorStateResponse:
    save_row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
    if save_row is None:
        raise ValueError("存档不存在")

    era = str(save_row["era"])
    ensure_save_m5_initialized(conn, save_id, era)

    outline_row = conn.execute("SELECT * FROM director_outlines WHERE save_id = ?", (save_id,)).fetchone()
    event_rows = conn.execute(
        """
        SELECT * FROM world_events
        WHERE save_id = ?
        ORDER BY COALESCE(event_year, 99999) ASC,
                 COALESCE(event_month, 1) ASC,
                 CASE WHEN event_tier = 'major' THEN 0 ELSE 1 END,
                 id ASC
        """,
        (save_id,),
    ).fetchall()
    butterfly_rows = conn.execute(
        "SELECT * FROM butterfly_logs WHERE save_id = ? ORDER BY id DESC",
        (save_id,),
    ).fetchall()
    forecast_rows = conn.execute(
        "SELECT * FROM upcoming_forecasts WHERE save_id = ? ORDER BY id DESC",
        (save_id,),
    ).fetchall()

    raw_factions = _safe_json(save_row["faction_dynamics_json"], [])
    factions: list[FactionDynamicItem] = []
    if isinstance(raw_factions, list):
        for fd in raw_factions:
            if isinstance(fd, dict) and fd.get("faction"):
                try:
                    factions.append(FactionDynamicItem.model_validate(fd))
                except Exception:
                    pass

    divine_watch = load_divine_watch_state(conn, save_row)

    transit = {r["item"]["id"] for r in json.loads(save_row["news_queue_json"]) if not r["delivered"]}
    butterflies = [_row_to_butterfly(row) for row in butterfly_rows]
    for bf in butterflies:
        bf.rumor_in_transit = f"r_bf_{bf.id}" in transit
    return DirectorStateResponse(
        save_id=save_id,
        era=era,
        current_date=str(save_row["current_date"] or ""),
        director_intensity=save_row["director_intensity"],
        fog_of_war=bool(save_row["fog_of_war"]),
        outline=_row_to_outline(outline_row),
        world_events=annotate([_row_to_event(r) for r in event_rows]),
        butterfly_logs=butterflies,
        upcoming_forecasts=[_row_to_forecast(r) for r in forecast_rows],
        faction_dynamics=factions,
        divine_watch=divine_watch,
    )


def _deterministic_fallback_world_tick(
    *,
    state: DirectorStateResponse,
    req: WorldTickRequest,
    protagonist_name: str,
    nearby_minors: list[WorldEventItem],
) -> dict[str, Any]:
    """
    Deterministic causal fallback when no LLM API key is configured or API call fails.
    Handles butterfly divergence AND automatically advances undisturbed minor events whose
    scheduled year/month has elapsed.
    """
    new_date, _ = _advance_date_label(state.current_date, req.advance_days, state.era)
    new_year = extract_year_from_date(new_date, state.era) or ERA_DEFAULT_YEAR.get(state.era, 2637)
    new_month = extract_month_from_date(new_date) or 6
    # Old memories and routine travel are not evidence of a fresh intervention.
    probe_text = req.major_event_note.strip()

    pending_majors = [e for e in state.world_events if e.status == "pending" and e.event_tier == "major"]
    event_updates: list[dict[str, Any]] = []
    butterflies: list[dict[str, Any]] = []
    forecasts: list[dict[str, Any]] = []
    factions: list[dict[str, Any]] = []
    npc_movements: list[dict[str, Any]] = []

    matched_event: WorldEventItem | None = None
    best_score = 0
    for ev in pending_majors:
        score = 10 if ev.title and ev.title in probe_text else 0
        for tok in ev.key_actors + ev.prerequisites:
            for sub in (tok, tok[:3], tok[-3:]):
                if len(sub) >= 2 and sub in probe_text:
                    score += 2
                    break
        for kw in ("八蛛矛", "冰火两仪眼", "天梦冰蚕", "冰碧帝皇蝎", "雪帝", "弑神级", "小舞", "千仞雪", "深渊"):
            if kw in ev.title + ev.canon_outcome and kw in probe_text:
                score += 4
        if score > best_score:
            best_score = score
            matched_event = ev

    if req.focus_event_id is not None:
        matched_event = next(e for e in state.world_events if e.id == req.focus_event_id)
        best_score = 10
    cause_text = req.major_event_note.strip() or req.activity_desc.strip() or f"{protagonist_name}推进了{req.advance_days}日"

    # Auto-advance undisturbed minor events whose scheduled date has now passed
    auto_canon_titles: list[str] = []
    for mev in nearby_minors:
        if not req.advance_days or mev.event_year is None or mev.dependency_state != "ready":
            continue
        m_mo = mev.event_month or 1
        if (mev.event_year, m_mo) <= (new_year, new_month):
            if matched_event and mev.parent_event_key == matched_event.event_key and (best_score >= 4 or req.major_event_note.strip()):
                continue
            event_updates.append(
                {
                    "event_id": mev.id,
                    "status": "canon",
                    "actual_outcome": f"主角未加干预，按原著脉络自然发生：{mev.canon_outcome}",
                }
            )
            auto_canon_titles.append(mev.title)

    if matched_event is not None and best_score >= 4:
        actual = (
            f"受「{cause_text}」的直接干预影响，原著节点《{matched_event.title}》前置条件已被打破，"
            f"原定结局偏离轨道，相关势力与角色被迫进入未知应对分支。"
        )
        event_updates.append(
            {
                "event_id": matched_event.id,
                "status": "diverged",
                "actual_outcome": actual,
            }
        )
        truth = (
            f"【不可违背的既定世界真相】由于{protagonist_name}引发了「{cause_text}」，"
            f"原著节点《{matched_event.title}》已发生重大蝴蝶偏离：{actual} 严禁再按原著结局演绎此节点。"
        )
        rumor = f"近期大陆暗流涌动，江湖传闻围绕「{matched_event.title}」发生了出人意料的变故，各方势力正在紧急查探内情……"
        butterflies.append(
            {
                "cause": cause_text,
                "world_truth": truth,
                "rumor_text": rumor,
                "location": matched_event.location,
                "known_by_player": False,
            }
        )
        fc_date, _ = _advance_date_label(new_date, max(14, req.advance_days * 2), state.era)
        forecasts.append(
            {
                "expected_date": fc_date,
                "location": matched_event.location or "大陆核心区",
                "title": f"连锁反噬：《{matched_event.title}》分歧后的余波",
                "spoiler_detail": (
                    f"因「{cause_text}」导致原著节点偏离，{('、'.join(matched_event.key_actors[:3]) or '相关势力')}"
                    f"将在后续数周内改变原本行动路线并展开暗中追查或提前布局。"
                ),
            }
        )
        if matched_event.key_actors:
            npc_movements.append(
                {
                    "name": matched_event.key_actors[0],
                    "life_status": None,
                    "note": f"[{new_date}] 受《{matched_event.title}》变故波及，正在暗中调整原定计划并追查变数来源。",
                }
            )
        factions.append(
            {
                "faction": "大陆核心势力" if state.era == "douluo_1" else "史莱克与各方势力",
                "interest": "查明事态变化的原因",
                "summary": f"针对《{matched_event.title}》的异常变动加强了情报搜集与外围戒备。",
                "date": new_date,
                "known_by_player": False,
            }
        )
        summary = f"时间推进至 {new_date}。因「{cause_text}」，原著节点《{matched_event.title}》已触发蝴蝶效应分歧，世界线产生新连锁预告。"
        director_cue = f"上一轮时间推演已令《{matched_event.title}》发生蝴蝶分歧，请在接下来的剧情中自然渗出江湖传闻或势力反应，严禁强行把剧情掰回原著。"
    else:
        next_minor = next((m for m in nearby_minors if m.title not in auto_canon_titles and m.dependency_state == "ready"), None)
        next_ev = next((ev for ev in pending_majors if ev.dependency_state == "ready"), None)
        factions.append({
            "faction": "斗罗大陆局势", "summary": f"{new_date}，各方势力按当地情报调整部署。",
            "date": new_date, "known_by_player": True,
        })
        focus_ev = next_minor or next_ev
        if focus_ev:
            forecasts.append(
                {
                    "expected_date": focus_ev.scheduled_time or new_date,
                    "location": focus_ev.location or "原著关键舞台",
                    "title": f"风雨欲来：{focus_ev.title}",
                    "spoiler_detail": f"若主角不加干预，即将按原著脉络发生：{focus_ev.canon_outcome}",
                }
            )
        summary = f"时间推进至 {new_date}，主角完成「{req.activity_desc}」" + (
            f"；期间原著小事件「{'、'.join(auto_canon_titles[:2])}」已在暗处自然发生。" if auto_canon_titles else "，大陆局势随之演进。"
        )
        director_cue = (
            f"时间已推进至 {new_date}，请以新时段与周边风声开场，可自然带出附近原著小事件「{focus_ev.title}」（{focus_ev.location}）的传闻或契机。"
            if focus_ev
            else f"时间已推进 {req.advance_days} 日，请推进当前大纲节点并引入新的互动契机。"
        )

    return {
        "new_date": new_date,
        "summary": summary,
        "event_updates": event_updates,
        "butterflies": butterflies,
        "npc_movements": npc_movements,
        "faction_dynamics": factions,
        "forecasts": forecasts,
        "director_cue": director_cue,
        "revised_arc_beats": None,
    }


async def run_world_tick(save_id: int, req: WorldTickRequest, *, job_id: int | None = None) -> WorldTickResponse:
    """
    M5 + V0.0.2 Living World, Minor-Event & Cultivation Progression Simulator:
      - Advances calendar date cleanly (`斗罗历XXXX年X月X日`) and season.
      - Automatically advances Douluo cultivation progress & restores MP when `advance_days > 0`.
      - Feeds BOTH upcoming major events AND nearby-year minor events (+ `douluo_lore.db` canon excerpts)
        into `world_director`, ensuring undisturbed canon plots advance naturally while intervened ones diverge.
    """
    with db_session() as conn:
        expected = revision(conn, save_id)
        state = load_director_state(conn, save_id)
        save_row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
        char_row = conn.execute("SELECT * FROM characters WHERE save_id = ?", (save_id,)).fetchone()
        npc_rows = conn.execute("SELECT * FROM npcs WHERE save_id = ? ORDER BY is_favorite DESC, id", (save_id,)).fetchall()
        nearby_minors, upcoming_majors = get_nearby_timeline_window(
            conn,
            save_id=save_id,
            era=state.era,
            current_date=state.current_date,
            minor_limit=6,
            major_limit=4,
        )
        focus_terms = " ".join([req.major_event_note, req.activity_desc,
                                *(e.title for e in upcoming_majors + nearby_minors)])
        mem_rows = agent_memories(conn, save_id, "world", focus_terms)

    focus = None
    if req.focus_event_id is not None:
        focus = next((e for e in state.world_events if e.id == req.focus_event_id), None)
        if not focus or focus.dependency_state != "disrupted":
            raise HTTPException(409, "指定节点已变化或不属于此存档，请刷新事件账本。")
        if not req.major_event_note.strip():
            raise HTTPException(422, "请说明该节点改变后的新前提。")
    protagonist_name = str(char_row["name"]) if char_row else "主角"
    current_turn = int(save_row["current_turn"]) if save_row else 0
    recent_context = "\n".join(r["summary_text"] for r in mem_rows)
    projected_date, projected_season = _advance_date_label(state.current_date, req.advance_days, state.era)
    lore_excerpts = _fetch_lore_excerpts_for_events(state.era, [e for e in nearby_minors if e.dependency_state == "ready"])

    system_prompt = (
        "你是《斗罗大陆》活世界模拟器与幕后剧情导演（World & Director Agent）。\n"
        "你的职责是在主角视线之外，结合【原著大事件】、【当前年份附近小事件】与【原著原文节选】，真实推演大陆格局、蝴蝶效应、NPC 幕后动向与未来连锁变故。\n"
        "【核心铁律】\n"
        "1. **未干扰则原著大小剧情正常发展**：若附近小事件或大事件的时间已到、且主角未破坏其前置条件，请将其标记为 `canon` 并在 `faction_dynamics` 或 `director_cue` 中自然渗出江湖风声，绝不凭空编造违背时间线的剧情！\n"
        "2. **已干扰则真实蝴蝶分歧**：严禁强行把已被主角打破前提的剧情掰回原著！若前置条件失效，必须将对应大/小事件标记为 `diverged` 或 `cancelled`，并推演合乎逻辑的真实后果写入 `butterflies`。\n"
        "3. `new_date` 必须严格沿用连续斗罗历格式（如 `斗罗历2637年7月1日` / `斗罗历12650年8月1日`），严禁输出公历年份。\n"
        "若指定 focus_event，依据玩家提供的新前提推演该节点的替代走向，必须提交对应 event_id 的 diverged 或 cancelled 结果及蝴蝶真相。\n"
        "禁止提前结算未来事件。waiting 表示等待前置，disrupted 只能重推分歧或取消，禁止标 canon。禁止将后台真相、未送达新闻或主角私密活动当作他人知识。\n"
        "依据各自目标、认知和日程推进人物之间的关系。npc_plans 仅填写有依据的新目标、分步日程和单向关系，缺项可省略。风闻需填真实事发地点。\n"
        "4. 必须输出严格合法 JSON 对象（不要任何多余解释），格式如下：\n"
        "{\n"
        '  "new_date": "推进后的新日期（斗罗历X年X月X日）",\n'
        '  "summary": "100-180字宏观世界演进小结",\n'
        '  "event_updates": [{"event_id": 1, "status": "canon|diverged|cancelled", "actual_outcome": "实际发生结果"}],\n'
        '  "butterflies": [{"cause": "诱因", "world_truth": "【不可违背的既定世界真相】...", "rumor_text": "可公开的传闻", "location": "事发地", "known_by_player": false}],\n'
        '  "npc_plans": [{"name":"已有人物","goal":"个人目标","steps":[{"activity":"行动","days":3}],"tie":{"target":"另一人","relation":"关系","note":"原因"}}],\n'
        '  "npc_movements": [{"name": "角色名", "life_status": null, "note": "幕后动向与盘算"}],\n'
        '  "faction_dynamics": [{"faction": "势力名", "counterpart":"利益相关方","stance":"合作或竞争","interest":"争取的资源或目标","summary": "最新动态", "date": "日期", "known_by_player": true}],\n'
        '  "forecasts": [{"expected_date": "预计时间", "location": "地点", "title": "预告标题", "spoiler_detail": "具体剧透变故"}],\n'
        '  "director_cue": "给叙事作家的下一轮隐形节奏指令（包含附近小事件引子；纯沙盒模式下可留空）",\n'
        '  "revised_arc_beats": [{"beat": "阶段节点", "status": "todo|active|done|revised"}]\n'
        "}"
    )

    user_prompt = json.dumps(
        {
            "era": state.era,
            "current_date": state.current_date,
            "projected_new_date": projected_date,
            "current_turn": current_turn,
            "protagonist": protagonist_name,
            "director_intensity": state.director_intensity,
            "advance_days": req.advance_days,
            "activity_desc": req.activity_desc,
            "major_event_note": req.major_event_note,
            "focus_event": focus.model_dump() if focus else None,
            "trigger_reason": req.trigger_reason,
            "upcoming_major_events": [e.model_dump() for e in upcoming_majors],
            "nearby_minor_events": [e.model_dump() for e in nearby_minors],
            "canon_lore_excerpts": lore_excerpts,
            "existing_butterflies": [b.world_truth for b in state.butterfly_logs[:6]],
            "recent_memories": recent_context,
            "memory_scope": "历史仅作因果参考，不算本轮新干预。仅知情条目不得传给未获知的角色或公开风闻。",
            "known_npcs": director_cast(npc_rows[:16]),
            "faction_history": [f.model_dump() for f in state.faction_dynamics[:8]],
            "current_outline": state.outline.model_dump(),
        },
        ensure_ascii=False,
    )

    used_fallback = False
    try:
        raw = await chat_completion(
            "world_director",
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            output="world", temperature=0.4,
        )
        sim = extract_and_clean_json(raw)
        if not isinstance(sim, dict):
            raise ValueError("推演输出非 JSON 对象")
        if focus and not any(
            isinstance(u, dict) and str(u.get("event_id")) == str(focus.id)
            and u.get("status") in ("diverged", "cancelled") and u.get("actual_outcome")
            for u in sim.get("event_updates", [])
        ):
            raise ValueError("指定节点缺少可用结果，使用本地分歧规则")
    except Exception:
        used_fallback = True
        sim = _deterministic_fallback_world_tick(
            state=state,
            req=req,
            protagonist_name=protagonist_name,
            nearby_minors=nearby_minors,
        )

    for field in ("npc_plans", "npc_movements", "event_updates", "forecasts", "faction_dynamics", "butterflies"):
        if not isinstance(sim.get(field), list):
            sim[field] = []
    new_date = projected_date  # A model cannot skip the travel clock.
    summary = str(sim.get("summary") or f"时间推进至 {new_date}，大陆局势悄然演进。").strip()
    director_cue = "" if state.director_intensity == "sandbox" else str(sim.get("director_cue") or "").strip()

    updated_events: list[WorldEventItem] = []
    new_butterflies: list[ButterflyLogItem] = []
    new_forecasts: list[UpcomingForecastItem] = []
    npc_movements: list[NpcMovementSummary] = []
    new_factions: list[FactionDynamicItem] = []
    cultivation_report = ""

    with db_session() as conn:
        begin_checked(conn, save_id, expected)
        settlement_jobs.guard(conn, save_id, job_id, "tick")
        # 0. Automatic Cultivation Progress, MP Recovery & MOD World Ticks during time advance / retreat
        enabled_mods_raw = (
            _safe_json(save_row["enabled_mods_json"], [])
            if "enabled_mods_json" in save_row.keys()
            else []
        )
        enabled_mods = [str(m) for m in enabled_mods_raw if isinstance(m, str)] if isinstance(enabled_mods_raw, list) else []

        if req.advance_days > 0 and char_row is not None:
            char_keys = char_row.keys()
            mod_states_raw = _safe_json(char_row["mod_states_json"], {}) if "mod_states_json" in char_keys else {}
            status_tags_raw = _safe_json(char_row["status_tags_json"], [])
            ds_raw = _safe_json(char_row["douluo_state_json"], {})
            temp_char = CharacterCreatePayload(
                name=str(char_row["name"] or "主角"),
                enable_douluo=bool(char_row["enable_douluo"]),
                douluo_state=DouluoState.model_validate(ds_raw or {}),
                status_tags=status_tags_raw if isinstance(status_tags_raw, list) else [],
                mod_states=mod_states_raw if isinstance(mod_states_raw, dict) else {},
            )
            mod_override = merge_douluo_overrides(enabled_mods, temp_char, temp_char.mod_states)
            if temp_char.enable_douluo:
                ds_obj = normalize_douluo_state(temp_char.douluo_state, mod_override)
                updated_ds, cultivation_report = advance_cultivation_by_days(
                    ds_obj,
                    req.advance_days,
                    req.activity_desc,
                    override=mod_override,
                )
                temp_char.douluo_state = updated_ds

            mod_reports: list[str] = []
            if enabled_mods:
                temp_char, mod_reports = run_all_mod_world_ticks(
                    enabled_mods,
                    req.advance_days,
                    req.activity_desc,
                    temp_char,
                )

            conn.execute(
                """
                UPDATE characters
                SET douluo_state_json = ?, status_tags_json = ?, mod_states_json = ?
                WHERE save_id = ?
                """,
                (
                    temp_char.douluo_state.model_dump_json(),
                    json.dumps(temp_char.status_tags, ensure_ascii=False),
                    json.dumps(temp_char.mod_states, ensure_ascii=False),
                    save_id,
                ),
            )
            if mod_reports:
                mod_rep_text = " ".join(mod_reports)
                cultivation_report = f"{cultivation_report}\n{mod_rep_text}".strip() if cultivation_report else mod_rep_text
            if cultivation_report:
                summary = f"{summary}\n【修炼与 MOD 结算】{cultivation_report}"

        from app.services.living import load
        from app.services.lives import options
        policy=options(load(conn,save_id))
        if not policy["原作偏离"] and not focus:
            sim["event_updates"]=[c for c in sim["event_updates"] if isinstance(c,dict) and c.get("status")=="canon"]
            sim["butterflies"]=[]
        updated_events = resolve_events(conn, state.world_events, sim["event_updates"],
                                        new_date, state.era, advance=req.advance_days > 0 and not policy["等待主角"])
        reports: list[RumorItem] = []
        if focus and not any(isinstance(b, dict) and b.get("world_truth") for b in sim["butterflies"]):
            sim["butterflies"].append({"cause": req.major_event_note,
                                       "world_truth": f"《{focus.title}》已改变。{focus.actual_outcome}"})

        # 2. Insert butterfly_logs + permanent HEM
        for bf in sim.get("butterflies") or []:
            if not isinstance(bf, dict):
                continue
            cause = str(bf.get("cause") or req.major_event_note or req.activity_desc).strip()
            truth = str(bf.get("world_truth") or "").strip()
            if not truth:
                continue
            rumor = str(bf.get("rumor_text") or "").strip()
            if conn.execute("SELECT 1 FROM butterfly_logs WHERE save_id=? AND world_truth=?", (save_id, truth)).fetchone():
                continue
            known = 1 if bf.get("known_by_player") is True else 0
            if not known and truth in rumor:
                rumor = ""
            cur = conn.execute(
                """
                INSERT INTO butterfly_logs (save_id, trigger_turn, cause, world_truth, rumor_text, known_by_player)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (save_id, current_turn, cause, truth, rumor, known),
            )
            bf_row = conn.execute("SELECT * FROM butterfly_logs WHERE id = ?", (cur.lastrowid,)).fetchone()
            new_butterflies.append(_row_to_butterfly(bf_row))
            if rumor:
                reports.append(RumorItem(
                    id=f"r_bf_{bf_row['id']}", category="headline", title=f"大陆异闻 · 第{bf_row['id']}期",
                    content=rumor, location=str(bf.get("location") or "异地"), date=new_date,
                    source="斗罗风闻报·号外",
                ))

            dup_hem = conn.execute(
                "SELECT 1 FROM memory_summaries WHERE save_id = ? AND memory_type = 'HEM' AND summary_text = ?",
                (save_id, truth),
            ).fetchone()
            if not dup_hem:
                conn.execute(
                    """
                    INSERT INTO memory_summaries (
                        save_id, start_turn, end_turn, summary_text, memory_type, event_date, location
                    ) VALUES (?, ?, ?, ?, 'HEM', ?, ?)
                    """,
                    (save_id, current_turn, current_turn, truth, new_date, str(save_row["current_location"] or "")),
                )

        # 3. Fold NPC behind-the-scenes movements into npcs.notes / life_status
        for mv in sim.get("npc_movements") or []:
            if not isinstance(mv, dict) or not str(mv.get("name") or "").strip():
                continue
            name = str(mv["name"]).strip()
            note = str(mv.get("note") or "").strip()
            life_st = mv.get("life_status")
            if life_st=="dead" and not policy["允许死亡"]:
                life_st="injured"
            if life_st not in ("alive", "injured", "missing", "dead"):
                life_st = None
            if not note and not life_st:
                continue
            existing_npc = conn.execute(
                "SELECT id, notes, life_status, is_favorite FROM npcs WHERE save_id = ? AND name = ?",
                (save_id, name),
            ).fetchone()
            if existing_npc:
                if existing_npc["life_status"]=="dead" and life_st and life_st!="dead":continue
                if life_st == "dead" and existing_npc["is_favorite"] and not note:
                    continue
                merged_notes = (
                    (str(existing_npc["notes"]).strip() + "\n" + note).strip()
                    if existing_npc["notes"] and note
                    else (note or str(existing_npc["notes"] or ""))
                )
                conn.execute(
                    "UPDATE npcs SET notes = ?, life_status = COALESCE(?, life_status) WHERE id = ?",
                    (merged_notes, life_st, existing_npc["id"]),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO npcs (
                        save_id, name, identity, life_status, known_by_player, notes
                    ) VALUES (?, ?, '幕后关联人物', ?, 0, ?)
                    """,
                    (save_id, name, life_st or "alive", note),
                )
            npc_movements.append(NpcMovementSummary(name=name, life_status=life_st, note=note))

        # 3b. Also update favorite NPCs' live whereabouts if provided in npc_movements
        for mv in sim.get("npc_movements") or []:
            if not isinstance(mv, dict) or not str(mv.get("name") or "").strip():
                continue
            loc = str(mv.get("current_location") or "").strip()
            act = str(mv.get("current_activity") or mv.get("note") or "").strip()
            if loc or act:
                conn.execute(
                    """
                    UPDATE npcs
                    SET current_location = CASE WHEN ? != '' THEN ? ELSE current_location END,
                        current_activity = CASE WHEN ? != '' THEN ? ELSE current_activity END,
                        activity_updated_at = ?
                    WHERE save_id = ? AND name = ?
                    """,
                    (loc, loc, act, act, new_date, save_id, str(mv["name"]).strip()),
                )

        from app.services.living import tick
        tick(conn,save_id,new_date,req.advance_days,current_turn)
        apply_social(conn, save_id, sim.get("npc_plans", []), day_delta=req.advance_days,
                     date=new_date, turn=current_turn,
                     occupied={m.name for m in npc_movements if m.note})

        # 4. Insert spoiler-guarded upcoming_forecasts
        for fc in (sim.get("forecasts") or [])[:3]:
            if not isinstance(fc, dict):
                continue
            ftitle = str(fc.get("title") or "").strip()
            fdetail = str(fc.get("spoiler_detail") or "").strip()
            if not ftitle or not fdetail:
                continue
            cur = conn.execute(
                """
                INSERT INTO upcoming_forecasts (
                    save_id, expected_date, location, title, spoiler_detail, revealed
                ) VALUES (?, ?, ?, ?, ?, 0)
                """,
                (
                    save_id,
                    str(fc.get("expected_date") or new_date).strip(),
                    str(fc.get("location") or "斗罗大陆").strip(),
                    ftitle,
                    fdetail,
                ),
            )
            fc_row = conn.execute("SELECT * FROM upcoming_forecasts WHERE id = ?", (cur.lastrowid,)).fetchone()
            new_forecasts.append(_row_to_forecast(fc_row))

        # 5. Merge faction_dynamics & update date/season
        existing_factions = [f.model_dump() for f in state.faction_dynamics]
        for fd in sim.get("faction_dynamics") or []:
            if not isinstance(fd, dict) or not str(fd.get("faction") or "").strip():
                continue
            item = FactionDynamicItem(
                faction=str(fd["faction"]).strip(),
                counterpart=str(fd.get("counterpart") or "").strip()[:60],
                stance=str(fd.get("stance") or "").strip()[:40],
                interest=str(fd.get("interest") or "").strip()[:120],
                summary=str(fd.get("summary") or "").strip(),
                date=str(fd.get("date") or new_date).strip(),
                known_by_player=fd.get("known_by_player", True) is True,
            )
            if item.summary:
                new_factions.append(item)
                existing_factions.insert(0, item.model_dump())

        existing_factions = existing_factions[:12]

        # 5b. Fold newly created butterfly rumors & faction headlines into saves.rumors_json
        # Rotate out stale rumors when significant time elapses
        raw_rumors = _safe_json(save_row["rumors_json"], []) if "rumors_json" in save_row.keys() else []
        existing_rumors = prune_rumors(
            [r for r in raw_rumors if isinstance(r, dict) and r.get("title")],
            new_date,
            state.era,
            max_items=2 if req.advance_days >= 15 else 4,
            max_age_days=MAX_RUMOR_AGE_DAYS,
        )
        for old_r in existing_rumors:
            old_r["is_new"] = False
        seen_titles = {str(r.get("title")) for r in existing_rumors}
        for fd in new_factions:
            if fd.known_by_player:
                rtitle = f"{fd.faction}最新动向"
                if rtitle not in seen_titles:
                    reports.append(RumorItem(
                        id=f"r_fd_{current_turn}_{len(reports)}", category="rumor",
                        title=rtitle, content=fd.summary, location=save_row["current_location"],
                        date=new_date, source="酒馆行商传闻",
                    ))
                    seen_titles.add(rtitle)
        existing_rumors = prune_rumors(existing_rumors, new_date, state.era, max_items=MAX_ACTIVE_RUMORS)

        conn.execute(
            """
            UPDATE saves
            SET "current_date" = ?,
                season = COALESCE(?, season),
                faction_dynamics_json = ?,
                rumors_json = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                new_date,
                projected_season,
                json.dumps(existing_factions, ensure_ascii=False),
                json.dumps(existing_rumors, ensure_ascii=False),
                save_id,
            ),
        )

        published, _ = distribute(conn, save_id, reports, existing_rumors)
        conn.execute("UPDATE saves SET rumors_json=? WHERE id=?", (json.dumps(published, ensure_ascii=False), save_id))

        # 6. Update director outline & cue
        revised_beats = sim.get("revised_arc_beats")
        if isinstance(revised_beats, list) and revised_beats:
            clean_beats = [
                {"beat": str(b["beat"]).strip(), "status": b.get("status", "todo")}
                for b in revised_beats
                if isinstance(b, dict) and str(b.get("beat") or "").strip()
            ]
            if clean_beats:
                conn.execute(
                    """
                    UPDATE director_outlines
                    SET arc_beats_json = ?, last_director_cue = ?, stagnation_counter = 0,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE save_id = ?
                    """,
                    (json.dumps(clean_beats, ensure_ascii=False), director_cue, save_id),
                )
        elif director_cue:
            conn.execute(
                """
                UPDATE director_outlines
                SET last_director_cue = ?, stagnation_counter = 0, updated_at = CURRENT_TIMESTAMP
                WHERE save_id = ?
                """,
                (director_cue, save_id),
            )

        refreshed_state = load_director_state(conn, save_id)
        settlement_jobs.advance(conn, save_id, job_id, "tick")

    # Douluo 2 Tang San God Realm periodic observation & intervention check
    if state.era == "douluo_2":
        try:
            dw_res = await evaluate_divine_watch(
                save_id,
                trigger_reason=req.trigger_reason,
                recent_summary=summary,
                job_id=job_id,
            )
            if dw_res is not None:
                refreshed_state = refreshed_state.model_copy(update={"divine_watch": dw_res})
        except Exception:
            pass

    return WorldTickResponse(
        new_date=new_date,
        summary=summary,
        used_fallback=used_fallback,
        cultivation_report=cultivation_report,
        updated_events=updated_events,
        new_butterflies=new_butterflies,
        new_forecasts=new_forecasts,
        npc_movements=npc_movements,
        npc_movement_count=len(npc_movements),
        faction_dynamics=new_factions,
        director_cue=director_cue,
        state=refreshed_state,
    )


def _deterministic_world_pulse(
    *,
    era: str,
    current_date: str,
    current_location: str,
    fav_npcs: list[dict[str, Any]],
    public_events: list[WorldEventItem],
) -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    era_spots = {
        "douluo_1": ["索托城大斗魂场", "诺丁城东市酒馆", "史莱克学院操场", "天斗城拍卖行", "星斗大森林外围营地"],
        "douluo_2": ["史莱克城海神湖畔", "明德堂外街魂导工坊", "聚宝阁前庭", "斗魂区训练场", "星斗外围驿站"],
        "douluo_3": ["东海城魂师协会", "史莱克城锻造师公会", "傲来城码头茶寮", "传灵塔大厅", "天海联盟演武场"],
    }.get(era, ["魂师公会广场", "城中橡木酒馆", "武魂分殿前街"])

    activities = [
        "正在整理随身魂导器并擦拭武器，似乎在为接下来的历练做准备",
        "独自在角落静坐吐纳，偶尔留意来往魂师口中的最新风声",
        "正与当地商贩或同门低声交谈，打听近来附近魂兽动向与奇物消息",
        "刚结束一场切磋演练，在廊下歇脚品茶，神情若有所思",
        "正翻阅一卷魂师见闻录，似乎在等待某位熟人或约定之人现身",
    ]
    npc_updates: list[dict[str, str]] = []
    for idx, npc in enumerate(fav_npcs):
        loc = str(npc.get("current_location") or "").strip() or era_spots[(idx + len(current_date)) % len(era_spots)]
        act = activities[(idx + len(str(npc.get("name") or ""))) % len(activities)]
        npc_updates.append(
            {
                "name": str(npc["name"]),
                "current_location": loc,
                "current_activity": npc.get("scheduled") or act,
            }
        )

    rumors: list[dict[str, Any]] = []
    focus_ev = public_events[0] if public_events else None
    if focus_ev:
        rumors.append(
            {
                "category": "headline",
                "title": f"大陆焦点：{focus_ev.title}",
                "content": f"据各地行商传回消息，{focus_ev.location or '大陆核心地带'}近来围绕「{focus_ev.title}」风起云涌，不少年轻魂师正慕名赶往一探究竟。",
                "location": focus_ev.location or "斗罗大陆",
                "source": "斗罗风闻报·头版",
            }
        )
    else:
        rumors.append(
            {
                "category": "headline",
                "title": f"{current_location or '周边城镇'}魂师行会新告示",
                "content": f"{current_date}，魂师行会贴出最新猎魂与护送委托，城中客栈与铁匠铺也热闹了不少。",
                "location": current_location or "斗罗大陆",
                "source": "斗罗风闻报·头版",
            }
        )
    rumors.append(
        {
            "category": "rumor",
            "title": f"{current_location or '城郊'}一带的魂兽异动传闻",
            "content": "几位刚返城的猎魂小队在酒馆低声议论，近来林间隐约出现稀有百年至千年魂兽的踪迹，引得不少魂师蠢蠢欲动。",
            "location": current_location or "附近林区",
            "source": "橡木酒馆传闻",
        }
    )
    if npc_updates:
        top = npc_updates[0]
        rumors.append(
            {
                "category": "gossip",
                "title": f"市井目击：{top['name']}现身{top['current_location']}",
                "content": f"有路过的冒险者声称在{top['current_location']}见过{top['name']}的身影，听说对方{top['current_activity']}。",
                "location": top["current_location"],
                "source": "街头巷尾八卦",
            }
        )
    return npc_updates, rumors


async def run_world_pulse(save_id: int, reason: str = "auto", *, job_id: int | None = None) -> WorldPulseResponse:
    """
    V0.0.3 Lightweight Background Living-World Pulse:
      1. Simulates live whereabouts (`current_location` + `current_activity`) for all favorited/watched NPCs
         so the player can inspect what they are doing and travel there to actually meet them.
      2. Publishes 2-3 fresh 《斗罗风闻报》 entries (headline / rumor / gossip) grounded in canon timeline,
         butterfly rumors, and current locale.
    """
    with db_session() as conn:
        expected = revision(conn, save_id)
        save_row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
        if save_row is None:
            raise ValueError("存档不存在")
        era = str(save_row["era"])
        current_date = str(save_row["current_date"] or "")
        current_location = str(save_row["current_location"] or "")
        fav_rows = conn.execute(
            """
            SELECT *
            FROM npcs
            WHERE save_id = ? AND is_favorite = 1 AND known_by_player = 1 AND life_status != 'dead'
            ORDER BY affinity DESC, id ASC
            LIMIT 8
            """,
            (save_id,),
        ).fetchall()
        # The public gazette cannot read private causes or pending canon.
        latest = conn.execute("""
            SELECT * FROM world_events WHERE save_id=? AND status='canon' AND event_year IS NOT NULL
            ORDER BY event_year DESC, event_month DESC, id DESC LIMIT 4
        """, (save_id,)).fetchall()
        now = ordinal(current_date, era)
        public_events = [_row_to_event(r) for r in latest if now is not None
                         and 0 <= now - day_number(r["event_year"],r["event_month"] or 1) <= 30]
        raw_rumors = _safe_json(save_row["rumors_json"], []) if "rumors_json" in save_row.keys() else []

    fav_list = [{k: row[k] for k in ("name", "identity", "current_location", "current_activity", "life_status")}
                for row in fav_rows]
    agendas = {row["name"]: read_mind(row) for row in fav_rows}
    planned = {name: mind.activity() if mind.elapsed < sum(step.days for step in mind.steps) else ""
               for name, mind in agendas.items()}
    for person in fav_list:
        if planned[person["name"]]:
            person["current_activity"] = planned[person["name"]]
            person["scheduled"] = planned[person["name"]]
    fav_names = set(planned)
    used_fallback = False

    system_prompt = (
        "你是《斗罗大陆》活世界报馆主笔兼 NPC 生态模拟官。\n"
        "请结合当前时代、斗罗历日期、附近原著风声、蝴蝶效应与已收藏的重要 NPC 列表，同时完成两项轻量化推演：\n"
        "1. **watched_npc_updates**：为每一位特别关注 NPC 推演 TA 此刻正在哪个具体地点（尽量具体到城市/学院/魂导街/酒馆/森林某处）、正在做什么鲜活具体的事（20–55字，方便玩家真去该地点找 TA 时自然偶遇）。\n"
        "2. **rumors**：编写 2–3 条最新一期《斗罗风闻报》条目，涵盖 `headline`（大陆头条）、`rumor`（江湖流言）、`gossip`（酒馆八卦/目击）三类，文风轻松明快、有中世纪冒险报刊与魂师江湖烟火气，严禁直接剧透主角未触发的绝密底牌。\n"
        "人物间可因共同经历自然改变关系，未安排目标者可拟定合理的数日日程。仅使用已发生事件和已送达风闻，禁止提前报道后续原著或将私密目标写入报纸。\n"
        "只输出严格合法 JSON：\n"
        "{\n"
        '  "npc_plans": [{"name":"已关注者","goal":"个人目标","steps":[{"activity":"日程","days":3}],"tie":{"target":"另一人","relation":"关系","note":"原因"}}],\n'
        '  "summary": "一句话概述本期大陆风闻与人物动向",\n'
        '  "watched_npc_updates": [\n'
        '    {"name": "NPC名", "current_location": "具体地点", "current_activity": "此刻正在做的鲜活事情"}\n'
        "  ],\n"
        '  "rumors": [\n'
        '    {"category": "headline|rumor|gossip", "title": "10-20字报刊标题", "content": "45-100字正文", "location": "事发地", "source": "斗罗风闻报/酒馆行商/学院告示"}\n'
        "  ]\n"
        "}"
    )

    user_prompt = json.dumps(
        {
            "era": era,
            "current_date": current_date,
            "protagonist_location": current_location,
            "reason": reason,
            "watched_npcs": fav_list,
            "nearby_canon_events": [
                {"title": e.title, "time": e.scheduled_time, "location": e.location, "summary": e.canon_outcome[:80]}
                for e in public_events
            ],
            "delivered_reports": [r.get("content") for r in raw_rumors[:4] if isinstance(r, dict)],
            "recent_rumor_titles_to_avoid": [
                str(r.get("title")) for r in raw_rumors[:6] if isinstance(r, dict) and r.get("title")
            ],
        },
        ensure_ascii=False,
    )

    npc_updates: list[dict[str, str]] = []
    fresh_rumors_raw: list[dict[str, Any]] = []
    proposals = []
    summary = ""

    try:
        raw = await chat_completion(
            "world_director",
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            output="world", temperature=0.65,
        )
        parsed = extract_and_clean_json(raw)
        if not isinstance(parsed, dict):
            raise ValueError("world pulse output is not dict")
        summary = str(parsed.get("summary") or "").strip()
        if isinstance(parsed.get("npc_plans"), list):
            proposals = [p for p in parsed["npc_plans"][:16]
                         if isinstance(p, dict) and isinstance(p.get("name"), str) and p["name"] in fav_names]
        for item in parsed.get("watched_npc_updates") or []:
            if isinstance(item, dict) and str(item.get("name") or "").strip():
                npc_updates.append(
                    {
                        "name": str(item["name"]).strip(),
                        "current_location": str(item.get("current_location") or "").strip(),
                        "current_activity": str(item.get("current_activity") or "").strip(),
                    }
                )
        for item in parsed.get("rumors") or []:
            if isinstance(item, dict) and str(item.get("title") or "").strip() and str(item.get("content") or "").strip():
                fresh_rumors_raw.append(item)
        if not npc_updates and fav_list:
            fb_npcs, _ = _deterministic_world_pulse(
                era=era,
                current_date=current_date,
                current_location=current_location,
                fav_npcs=fav_list,
                public_events=public_events,
            )
            npc_updates = fb_npcs
        if not fresh_rumors_raw:
            _, fb_rumors = _deterministic_world_pulse(
                era=era,
                current_date=current_date,
                current_location=current_location,
                fav_npcs=fav_list,
                public_events=public_events,
            )
            fresh_rumors_raw = fb_rumors
    except Exception:
        used_fallback = True
        npc_updates, fresh_rumors_raw = _deterministic_world_pulse(
            era=era,
            current_date=current_date,
            current_location=current_location,
            fav_npcs=fav_list,
            public_events=public_events,
        )
        summary = f"已更新 {len(npc_updates)} 位特别关注人物的行踪，并整理最新一期《斗罗风闻报》。"

    with db_session() as conn:
        begin_checked(conn, save_id, expected)
        settlement_jobs.guard(conn, save_id, job_id, "pulse")
        for nu in npc_updates:
            if nu["name"] not in fav_names:
                continue
            if planned[nu["name"]]:
                nu["current_activity"] = planned[nu["name"]]
                nu["current_location"] = ""
            conn.execute(
                """
                UPDATE npcs
                SET current_location = CASE WHEN ? != '' THEN ? ELSE current_location END,
                    current_activity = CASE WHEN ? != '' THEN ? ELSE current_activity END,
                    activity_updated_at = ?
                WHERE save_id = ? AND name = ?
                """,
                (
                    nu["current_location"],
                    nu["current_location"],
                    nu["current_activity"],
                    nu["current_activity"],
                    current_date or "刚刚",
                    save_id,
                    nu["name"],
                ),
            )

        if used_fallback:
            # Reuse an existing activity rather than giving a distant NPC a new location or a power increase.
            proposals = [{"name": nu["name"], "goal": "日常历练",
                          "steps": [{"activity": nu["current_activity"][:80], "days": 2},
                                    {"activity": "整理这次历练的见闻，准备后续行程", "days": 1}]}
                         for nu in npc_updates if nu["name"] in fav_names and not agendas[nu["name"]].steps]
        apply_social(conn, save_id, proposals, day_delta=0, date=current_date, turn=save_row["current_turn"])

        # Sliding window + edition rotation: keep at most 3 non-expired rumors from the previous edition
        existing_rumors = prune_rumors(
            [r for r in raw_rumors if isinstance(r, dict) and r.get("title")],
            current_date,
            era,
            max_items=3,
            max_age_days=MAX_RUMOR_AGE_DAYS,
        )
        # Mark older rumors as not new
        for old_r in existing_rumors:
            old_r["is_new"] = False
        seen_titles = {str(r.get("title")) for r in existing_rumors}
        fresh_items: list[RumorItem] = []
        for idx, rr in enumerate(fresh_rumors_raw[:3]):
            title = str(rr.get("title") or "").strip()
            content = str(rr.get("content") or "").strip()
            if not title or not content or title in seen_titles:
                continue
            cat = str(rr.get("category") or "rumor").strip().lower()
            if cat not in ("headline", "rumor", "gossip"):
                cat = "rumor"
            new_item = RumorItem(
                id=f"rm_{abs(hash(f'{current_date}_{title}_{idx}')) % 1000000}",
                category=cat,  # type: ignore[arg-type]
                title=title,
                content=content,
                location=str(rr.get("location") or current_location or "斗罗大陆").strip(),
                date=current_date,
                source=str(rr.get("source") or "斗罗风闻报").strip(),
                is_new=True,
            )
            fresh_items.append(new_item)
            seen_titles.add(title)

        published, added_count = distribute(conn, save_id, fresh_items, existing_rumors)
        existing_rumors = prune_rumors(
            published,
            current_date,
            era,
            max_items=MAX_ACTIVE_RUMORS,
            max_age_days=MAX_RUMOR_AGE_DAYS,
        )
        conn.execute(
            "UPDATE saves SET rumors_json = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (json.dumps(existing_rumors, ensure_ascii=False), save_id),
        )

        refreshed_fav_rows = conn.execute(
            "SELECT * FROM npcs WHERE save_id = ? AND is_favorite = 1 ORDER BY affinity DESC, id ASC",
            (save_id,),
        ).fetchall()
        settlement_jobs.advance(conn, save_id, job_id, "pulse")

    updated_npc_models: list[NpcResponse] = []
    for r in refreshed_fav_rows:
        rkeys = r.keys()
        rels = _safe_json(r["relations_json"], []) if "relations_json" in rkeys else []
        updated_npc_models.append(
            NpcResponse(
                id=int(r["id"]),
                save_id=int(r["save_id"]),
                name=r["name"],
                identity=r["identity"],
                power_desc=r["power_desc"],
                affinity=int(r["affinity"]),
                relationship=r["relationship"],
                life_status=r["life_status"],
                known_by_player=bool(r["known_by_player"]),
                personality_anchor=r["personality_anchor"] if "personality_anchor" in rkeys else "",
                affinity_monologue=r["affinity_monologue"] if "affinity_monologue" in rkeys else "",
                relations=rels if isinstance(rels, list) else [],
                appearance_state=r["appearance_state"] if "appearance_state" in rkeys else "",
                notes=r["notes"],
                is_favorite=bool(r["is_favorite"]) if "is_favorite" in rkeys else False,
                favorite_locked=bool(r["favorite_locked"]) if "favorite_locked" in rkeys else False,
                current_location=r["current_location"] if "current_location" in rkeys else "",
                current_activity=r["current_activity"] if "current_activity" in rkeys else "",
                activity_updated_at=r["activity_updated_at"] if "activity_updated_at" in rkeys else "",
            )
        )

    if era == "douluo_2":
        try:
            await evaluate_divine_watch(
                save_id,
                trigger_reason="periodic",
                recent_summary=summary,
                job_id=job_id,
            )
        except Exception:
            pass

    rumor_models = [RumorItem.model_validate(r) for r in existing_rumors]
    return WorldPulseResponse(
        updated_npcs=updated_npc_models,
        rumors=rumor_models,
        new_rumors_count=added_count,
        used_fallback=used_fallback,
        summary=f"已更新 {len(updated_npc_models)} 位关注人物行踪，收到 {added_count} 条风闻。",
    )

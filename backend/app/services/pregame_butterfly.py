from __future__ import annotations

import json
from typing import Any

from app.db import DATA_DIR
from app.mods.registry import active_mods, apply_aliases, canon_aliases, get_mod
from app.schemas.game import (
    DeducePregameButterfliesRequest,
    DeducePregameButterfliesResponse,
    PregameButterflyDraft,
    PregameEventUpdate,
    PregameNpcOverride,
)
from app.services.catalog_service import ERA_DEFAULT_YEAR, extract_year_from_date
from app.services.llm_router import chat_completion
from app.services.state_validator import extract_and_clean_json

SEED_EVENTS_PATH = DATA_DIR / "seed_world_events.json"
SEED_MINOR_EVENTS_PATH = DATA_DIR / "seed_minor_events.json"


def _load_era_canon_events(era: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for path, tier in ((SEED_EVENTS_PATH, "major"), (SEED_MINOR_EVENTS_PATH, "minor")):
        if not path.exists():
            continue
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(raw, list):
            for ev in raw:
                if isinstance(ev, dict) and ev.get("era") == era:
                    item = dict(ev)
                    item["event_tier"] = tier
                    out.append(item)
    out.sort(key=lambda e: (int(e.get("year") or 99999), int(e.get("month") or 1)))
    return out


def _build_baseline_mod_overrides(req: DeducePregameButterfliesRequest, start_year: int) -> dict[str, dict[str, Any]]:
    overrides: dict[str, dict[str, Any]] = {}
    for mod in active_mods(req.enabled_mods):
        mid = mod.manifest.id
        existing = mod.upgrade(req.character.mod_states.get(mid) or {})
        baseline = mod.pregame_override(existing, req.era, start_year)
        if baseline is not None:
            overrides[mid] = baseline
    return overrides


async def deduce_pregame_butterflies(
    req: DeducePregameButterfliesRequest,
) -> DeducePregameButterfliesResponse:
    """Deduce pre-game butterfly effects AND companion mod combat profiles from start year & backstory."""
    backstory = (req.pregame_backstory or "").strip()
    char_bg = (req.character.profile.background or "").strip()
    combined_history = "\n".join(x for x in (backstory, char_bg) if x).strip()

    start_year = (
        req.start_year
        or extract_year_from_date(req.start_date, req.era)
        or ERA_DEFAULT_YEAR.get(req.era, 2637)
    )
    baseline_mods = _build_baseline_mod_overrides(req, start_year)
    companions = active_mods(list(baseline_mods))
    if not combined_history:
        summary = "未填写改变原著前史的过往经历，开局之前将按原著既定历史发展。"
        for mod in companions:
            summary += mod.pregame_summary(baseline_mods[mod.manifest.id], start_year)
        return DeducePregameButterfliesResponse(
            has_butterflies=False,
            summary=summary,
            mod_state_overrides=baseline_mods,
            used_fallback=True,
        )

    all_events = _load_era_canon_events(req.era)
    past_events = [e for e in all_events if e.get("year") is not None and int(e["year"]) < start_year]
    upcoming_events = [e for e in all_events if e.get("year") is None or int(e["year"]) >= start_year][:10]

    aliases = canon_aliases(req.enabled_mods, req.era)

    def _norm_ev(ev: dict[str, Any]) -> dict[str, Any]:
        t = str(ev.get("title") or "")
        co = str(ev.get("canon_outcome") or "")
        ka = list(ev.get("key_actors") or [])
        if aliases:
            t = apply_aliases(t, aliases)
            co = apply_aliases(co, aliases)
            ka = [apply_aliases(str(x), aliases) for x in ka]
        return {
            "event_key": str(ev.get("event_key") or ""),
            "title": t,
            "year": ev.get("year"),
            "scheduled_time": str(ev.get("scheduled_time") or ""),
            "location": str(ev.get("location") or ""),
            "key_actors": ka,
            "canon_outcome": co[:160],
        }

    mod_override_inst = ""
    mod_override_schema = ""
    if baseline_mods:
        mod_override_inst = (
            "4. **MOD 人物档案补完（mod_state_overrides）**：当前存档启用了扩展人物 MOD（见 user_prompt 中的 `baseline_mod_states`）。"
            "请按前史调整基准档案，沿用原字段结构。\n"
        ) + "".join(mod.pregame_guidance for mod in companions)
        examples = {mod.manifest.id: mod.pregame_example or baseline_mods[mod.manifest.id]
                    for mod in companions}
        mod_override_schema = '  "mod_state_overrides": ' + json.dumps(examples, ensure_ascii=False) + "\n"

    system_prompt = (
        "你是《斗罗大陆》活世界因果律推演引擎（Pre-Game Butterfly Simulator）。\n"
        "玩家选择在开局年份之前拥有一段【主角过往经历 / 前史干预】（例如提前截胡机缘、救下/杀死原著关键人物、早年拜师或破坏某个事件）。\n"
        "请你严格按照斗罗世界观逻辑，从因果链条推演在**正式开局第一段剧情之前**，这段过往经历是否已经引发了蝴蝶效应！\n"
        "【推演铁律】\n"
        "1. 敢于推演彻底而真实的连锁后果（例如：若主角幼时杀了唐三，那么唐昊必定发狂追杀凶手、小舞从未结识唐三、玉小刚不会收徒也不会前往史莱克、所有以唐三为前提的原著事件均须标记为 `diverged` 或 `cancelled`！）。\n"
        "2. 若主角的过往经历只是普通成长背景、并未实质干扰原著主线人物与机缘，请诚实设置 `has_butterflies: false` 并返回空数组，绝不强行编造蝴蝶效应。\n"
        "3. `world_truth` 必须清晰有力，供开局第一段正文作为最高优先级既定世界真相严格遵守。\n"
        f"{mod_override_inst}"
        "只输出严格合法 JSON：\n"
        "{\n"
        '  "has_butterflies": true,\n'
        '  "summary": "100-180字总结主角过往经历对开局前世界格局造成的连锁变化",\n'
        '  "event_updates": [\n'
        '    {"event_key": "对应事件event_key", "title": "事件标题", "status": "diverged|cancelled", "actual_outcome": "开局前实际发生的新结果"}\n'
        "  ],\n"
        '  "butterflies": [\n'
        '    {"cause": "主角过往行为诱因", "world_truth": "【不可违背的开局世界真相】...", "rumor_text": "开局时江湖/坊间流传的版本", "known_by_player": true}\n'
        "  ],\n"
        '  "npc_overrides": [\n'
        '    {"name": "角色名", "identity": "身份", "power_desc": "实力", "life_status": "alive|injured|missing|dead", "relationship": "关系(如死敌/追杀/未识)", "affinity": 0, "current_location": "开局时实际所在地点", "notes": "受蝴蝶效应影响后的现状与动向", "known_by_player": false}\n'
        "  ]"
        + (",\n" + mod_override_schema if mod_override_schema else "\n")
        + "}"
    )

    user_prompt = json.dumps(
        {
            "era": req.era,
            "start_year": start_year,
            "start_date": req.start_date or f"斗罗历{start_year}年",
            "start_location": req.start_location,
            "protagonist": {
                "name": req.character.name,
                "age": req.character.profile.age,
                "soul_power": req.character.douluo_state.soul_power,
                "martial_souls": [ms.name for ms in req.character.douluo_state.martial_souls],
            },
            "enabled_mods": req.enabled_mods,
            "baseline_mod_states": baseline_mods,
            "player_pregame_backstory": backstory,
            "character_background": char_bg,
            "past_canon_events_before_start": [_norm_ev(e) for e in past_events],
            "upcoming_canon_events_near_start": [_norm_ev(e) for e in upcoming_events],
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
            temperature=0.35,
        )
        data = extract_and_clean_json(raw)
        if not isinstance(data, dict):
            raise ValueError("开局前蝴蝶推演结果非 JSON 对象")
    except Exception:
        used_fallback = True
        hit_events: list[dict[str, Any]] = []
        for ev in (past_events + upcoming_events):
            actors = ev.get("key_actors") or []
            if any(len(str(a)) >= 2 and str(a) in combined_history for a in actors):
                hit_events.append(ev)
        if hit_events or len(backstory) >= 12:
            data = {
                "has_butterflies": True,
                "summary": f"已根据主角过往经历（{combined_history[:80]}）生成开局前世界真相记录（本地规则回退）。",
                "event_updates": [
                    {
                        "event_key": str(ev.get("event_key") or ""),
                        "title": str(ev.get("title") or ""),
                        "status": "diverged",
                        "actual_outcome": f"受主角过往经历影响，原著节点《{ev.get('title')}》已在开局前发生偏离。",
                    }
                    for ev in hit_events[:4]
                ],
                "butterflies": [
                    {
                        "cause": backstory[:80] or combined_history[:80],
                        "world_truth": f"【不可违背的开局世界真相】在正式开局之前，主角曾经历：{combined_history[:240]}。所有相关人物与势力均已承受其真实连锁后果。",
                        "rumor_text": "开局前大陆暗流已悄然改道，坊间流传着与往昔截然不同的风声。",
                        "known_by_player": True,
                    }
                ],
                "npc_overrides": [],
                "mod_state_overrides": baseline_mods,
            }
        else:
            data = {
                "has_butterflies": False,
                "summary": "未检测到显著改变原著历史的前史干预，将按原著既定历史开局。",
                "event_updates": [],
                "butterflies": [],
                "npc_overrides": [],
                "mod_state_overrides": baseline_mods,
            }

    event_updates: list[PregameEventUpdate] = []
    for item in data.get("event_updates") or []:
        if isinstance(item, dict) and item.get("title") and item.get("actual_outcome"):
            try:
                event_updates.append(PregameEventUpdate.model_validate(item))
            except Exception:
                pass

    butterflies: list[PregameButterflyDraft] = []
    for item in data.get("butterflies") or []:
        if isinstance(item, dict) and item.get("world_truth"):
            try:
                butterflies.append(PregameButterflyDraft.model_validate(item))
            except Exception:
                pass

    npc_overrides: list[PregameNpcOverride] = []
    for item in data.get("npc_overrides") or []:
        if isinstance(item, dict) and item.get("name"):
            try:
                npc_overrides.append(PregameNpcOverride.model_validate(item))
            except Exception:
                pass

    # Merge and normalize mod_state_overrides
    final_mod_overrides: dict[str, dict[str, Any]] = dict(baseline_mods)
    raw_mod_ov = data.get("mod_state_overrides")
    if isinstance(raw_mod_ov, dict):
        for mid, raw_st in raw_mod_ov.items():
            if mid not in baseline_mods or not isinstance(raw_st, dict):
                continue
            mod = get_mod(mid)
            merged = dict(baseline_mods[mid])
            merged.update(raw_st)
            if mod is not None:
                final_mod_overrides[mid] = mod.prepare_state(mod.current_state(merged), req.character)
            else:
                final_mod_overrides[mid] = merged

    has_bf = bool(data.get("has_butterflies", False)) or bool(butterflies or event_updates or npc_overrides)
    return DeducePregameButterfliesResponse(
        has_butterflies=has_bf,
        summary=str(data.get("summary") or "").strip(),
        event_updates=event_updates,
        butterflies=butterflies,
        npc_overrides=npc_overrides,
        mod_state_overrides=final_mod_overrides,
        used_fallback=used_fallback,
    )

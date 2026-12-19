from __future__ import annotations

import json
import sqlite3
from fastapi import APIRouter, HTTPException, Query, Response, status

from app.db import db_session
from app.mods.registry import (
    get_mod, merge_douluo_overrides, normalize_all_mod_states, seed_mod_initial_records,
    validate_mod_combination,
)
from app.schemas.character import AvatarConfig
from app.schemas.game import (
    CharacterCreatorPresetItem, CharacterCreatorPresetSaveRequest,
    DeducePregameButterfliesRequest, DeducePregameButterfliesResponse, ExpandCharacterRequest,
    ExpandCharacterResponse, MessageResponse, MessagePage, NpcFavoritePatchRequest, NpcResponse,
    ParseLoreRequest, ParseLoreResponse, RegenerateOpeningPitchRequest,
    RegenerateOpeningPitchResponse, RumorItem, SaveCreateRequest, SaveFullStateResponse,
    SaveResponse, SaveSettingsPatchRequest,
)
from app.services.catalog_service import extract_year_from_date
from app.services.llm_router import LLMConfigError
from app.services.pregame_butterfly import deduce_pregame_butterflies
from app.services.state_validator import ensure_initial_rings_deterministic, normalize_douluo_state
from app.services.style_presets import should_auto_favorite_npc
from app.services.turn_pipeline import (
    ensure_initial_items_and_talents_deterministic, expand_character_card, parse_character_lore,
    regenerate_opening_pitch,
)
from app.services.world_simulator import ensure_save_m5_initialized
from app.services.save_state import _safe_json_loads, row_to_save, row_to_npc, load_save_full_state
from app.services.message_history import load_save_messages_list


router = APIRouter(prefix="/api/saves", tags=["saves"])

@router.post("/parse-lore", response_model=ParseLoreResponse)
async def parse_lore(payload: ParseLoreRequest) -> ParseLoreResponse:
    try:
        return await parse_character_lore(payload.long_lore, payload.era)
    except LLMConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"长设定解析失败：{exc}") from exc


@router.post("/expand-character", response_model=ExpandCharacterResponse)
async def expand_character(payload: ExpandCharacterRequest) -> ExpandCharacterResponse:
    return await expand_character_card(payload)


@router.post("/regenerate-opening-pitch", response_model=RegenerateOpeningPitchResponse)
async def regenerate_opening_pitch_endpoint(
    payload: RegenerateOpeningPitchRequest,
) -> RegenerateOpeningPitchResponse:
    return await regenerate_opening_pitch(payload)


@router.post("/deduce-pregame-butterflies", response_model=DeducePregameButterfliesResponse)
async def deduce_pregame_butterflies_endpoint(
    payload: DeducePregameButterfliesRequest,
) -> DeducePregameButterfliesResponse:
    return await deduce_pregame_butterflies(payload)


def _row_to_creator_preset(row: sqlite3.Row) -> CharacterCreatorPresetItem:
    raw_payload = _safe_json_loads(row["payload_json"], {})
    era_val = row["era"] if row["era"] in ("douluo_1", "douluo_2", "douluo_3") else "douluo_1"
    return CharacterCreatorPresetItem(
        id=int(row["id"]),
        name=str(row["name"]),
        era=era_val,  # type: ignore[arg-type]
        summary=str(row["summary"] or ""),
        payload=raw_payload if isinstance(raw_payload, dict) else {},
        created_at=str(row["created_at"] or ""),
        updated_at=str(row["updated_at"] or ""),
    )


@router.get("/character-presets", response_model=list[CharacterCreatorPresetItem])
def list_character_presets() -> list[CharacterCreatorPresetItem]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM character_presets ORDER BY updated_at DESC, id DESC"
        ).fetchall()
    return [_row_to_creator_preset(r) for r in rows]


@router.post("/character-presets", response_model=CharacterCreatorPresetItem)
def save_character_preset(payload: CharacterCreatorPresetSaveRequest) -> CharacterCreatorPresetItem:
    clean_name = payload.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="建卡预设名称不能为空")
    payload_str = json.dumps(payload.payload or {}, ensure_ascii=False)
    with db_session() as conn:
        existing = conn.execute(
            "SELECT id FROM character_presets WHERE name = ?",
            (clean_name,),
        ).fetchone()
        if existing is not None:
            conn.execute(
                """
                UPDATE character_presets
                SET era = ?, summary = ?, payload_json = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (payload.era, payload.summary.strip(), payload_str, existing["id"]),
            )
            preset_id = int(existing["id"])
        else:
            cur = conn.execute(
                """
                INSERT INTO character_presets (name, era, summary, payload_json)
                VALUES (?, ?, ?, ?)
                """,
                (clean_name, payload.era, payload.summary.strip(), payload_str),
            )
            preset_id = int(cur.lastrowid)
        row = conn.execute("SELECT * FROM character_presets WHERE id = ?", (preset_id,)).fetchone()
    return _row_to_creator_preset(row)


@router.delete("/character-presets/{preset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_character_preset(preset_id: int) -> Response:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM character_presets WHERE id = ?", (preset_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="建卡预设不存在")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("", response_model=list[SaveResponse])
def list_saves() -> list[SaveResponse]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM saves ORDER BY updated_at DESC, id DESC").fetchall()
    return [row_to_save(row) for row in rows]


@router.post("", response_model=SaveResponse, status_code=status.HTTP_201_CREATED)
def create_save(payload: SaveCreateRequest) -> SaveResponse:
    enabled_mods = list(dict.fromkeys(payload.enabled_mods or []))
    mod_errors = validate_mod_combination(enabled_mods)
    if mod_errors:
        raise HTTPException(status_code=400, detail="；".join(mod_errors))

    for key in enabled_mods:
        addon = get_mod(key)
        if addon and addon.manifest.era_scope and payload.era not in addon.manifest.era_scope:
            raise HTTPException(409, f"{key} 不适用当前时代")
    resolved_start_year = payload.start_year or extract_year_from_date(payload.current_date, payload.era)

    char = payload.character.model_copy(deep=True)
    for mid in enabled_mods:
        mod = get_mod(mid)
        if mod is not None:
            raw = mod.upgrade(char.mod_states[mid]) if char.mod_states.get(mid) else {}
            initial = mod.initial_state(raw, payload.era, resolved_start_year)
            char, norm_st, _ = mod.on_enable(char, initial, payload.era)
            char.mod_states[mid] = mod.current_state(norm_st)

    if enabled_mods:
        char.mod_states = normalize_all_mod_states(enabled_mods, char.mod_states, char)
    override = merge_douluo_overrides(enabled_mods, char, char.mod_states)
    if char.enable_douluo:
        char = ensure_initial_rings_deterministic(
            char,
            is_awakening_start=payload.is_awakening_start,
            enabled_mods=enabled_mods,
        )
        char.douluo_state = normalize_douluo_state(char.douluo_state, override)
    if enabled_mods:
        char.mod_states = normalize_all_mod_states(enabled_mods, char.mod_states, char)

    if resolved_start_year and char.profile.age is not None and char.profile.birth_year is None:
        char.profile.birth_year = resolved_start_year - char.profile.age

    # If the player skipped Step 4 AI expansion and left items/talents completely blank,
    # ensure era/MOD-appropriate starter items & grounded talent are still auto-populated.
    if not char.profile.summary_card.strip():
        char = ensure_initial_items_and_talents_deterministic(
            char,
            era=payload.era,
            start_year=resolved_start_year,
            start_location=payload.current_location,
            enabled_mods=enabled_mods,
        )

    initial_rumors = [
        RumorItem(
            id="rm_init_headline",
            category="headline",
            title=f"{payload.current_location or '斗罗大陆'}风物志 · 创刊号",
            content=(
                f"{payload.current_date.strip()}，{payload.current_location.strip() or '大陆各地'}往来商队络绎不绝。"
                "魂师行会与酒馆正流传着关于各大魂师学院招新与附近猎魂小队收获的新鲜消息。"
            ),
            location=payload.current_location.strip() or "斗罗大陆",
            date=payload.current_date.strip(),
            source="斗罗风闻报·头版",
            is_new=True,
        ).model_dump(),
        RumorItem(
            id="rm_init_gossip",
            category="gossip",
            title="橡木酒馆夜话：初出茅庐的冒险者",
            content="酒馆老板擦着麦酒杯笑道，最近常有天赋不俗的少年魂师路过此地，或许不日便会有新的传说传开。",
            location=payload.current_location.strip() or "橡木酒馆",
            date=payload.current_date.strip(),
            source="酒馆行商传闻",
            is_new=True,
        ).model_dump(),
    ]

    with db_session() as conn:
        cursor = conn.execute(
            """
            INSERT INTO saves (
                name, era, current_date, time_of_day, season, weather,
                current_location, scene_summary, enable_danmaku,
                narrative_pov, writing_style, writing_style_custom,
                target_word_count, custom_word_min, custom_word_max, cot_depth,
                divine_watch_enabled, pregame_backstory,
                opening_pitch, rumors_json, enabled_mods_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.name.strip(),
                payload.era,
                payload.current_date.strip(),
                payload.time_of_day.strip(),
                payload.season.strip(),
                payload.weather.strip(),
                payload.current_location.strip(),
                payload.scene_summary.strip(),
                1 if payload.enable_danmaku else 0,
                payload.narrative_pov,
                payload.writing_style or "douluo_canon",
                payload.writing_style_custom or "",
                payload.target_word_count or "standard",
                max(200, min(10000, int(payload.custom_word_min or 1200))),
                max(300, min(12000, int(payload.custom_word_max or 2000))),
                payload.cot_depth or "deep",
                1 if payload.divine_watch_enabled else 0,
                payload.pregame_backstory.strip(),
                payload.opening_pitch.strip(),
                json.dumps(initial_rumors, ensure_ascii=False),
                json.dumps(enabled_mods, ensure_ascii=False),
            ),
        )
        save_id = cursor.lastrowid
        conn.execute(
            """
            INSERT INTO characters (
                save_id, name, title, long_lore, profile_json, avatar_config_json, soul_bones_json,
                special_talents_json, status_tags_json, enable_douluo, douluo_state_json,
                enable_custom, custom_state_json, mod_states_json, gold_coins, categorized_inventory_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, '{}', ?, ?, ?)
            """,
            (
                save_id,
                char.name.strip() or payload.name.strip(),
                char.title.strip(),
                char.long_lore,
                char.profile.model_dump_json(),
                char.avatar_config.model_dump_json(),
                json.dumps([b.model_dump() for b in char.soul_bones], ensure_ascii=False),
                json.dumps([t.model_dump() for t in char.special_talents], ensure_ascii=False),
                json.dumps(char.status_tags, ensure_ascii=False),
                1 if char.enable_douluo else 0,
                char.douluo_state.model_dump_json(),
                json.dumps(char.mod_states, ensure_ascii=False),
                max(0, char.gold_coins),
                char.categorized_inventory.model_dump_json(),
            ),
        )

        # Seed the canon ledger before running MOD rewrite hooks.
        ensure_save_m5_initialized(conn, int(save_id), payload.era, start_year=resolved_start_year)

        # Seed all enabled MODs' worldbook entries, HEMs, NPCs, and DB hooks
        for mid in enabled_mods:
            seed_mod_initial_records(
                conn,
                save_id=int(save_id),
                era=payload.era,
                mod_id=mid,
                current_date=payload.current_date.strip(),
                current_location=payload.current_location.strip(),
                mod_state=char.mod_states.get(mid),
            )

        # Persist optional bundle: save-scoped worldbook entries, permanent HEMs, and initial NPCs
        for wb in payload.initial_worldbook_entries:
            conn.execute(
                """
                INSERT INTO worldbook_entries (
                    save_id, layer, era_scope, era_visibility, title, keywords_json, content, enabled, priority
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 100)
                """,
                (
                    save_id,
                    wb.layer,
                    payload.era,
                    wb.era_visibility,
                    wb.title.strip(),
                    json.dumps(wb.keywords, ensure_ascii=False),
                    wb.content.strip(),
                ),
            )

        for hem in payload.initial_hems:
            conn.execute(
                """
                INSERT INTO memory_summaries (
                    save_id, start_turn, end_turn, summary_text, memory_type, event_date, location
                ) VALUES (?, 0, 0, ?, 'HEM', ?, ?)
                """,
                (
                    save_id,
                    hem.summary_text.strip(),
                    hem.event_date.strip() or payload.current_date.strip(),
                    hem.location.strip() or payload.current_location.strip(),
                ),
            )

        for npc in payload.initial_npcs:
            auto_fav = 1 if should_auto_favorite_npc(payload.era, npc.name, npc.relationship, npc.affinity) else 0
            conn.execute(
                """
                INSERT INTO npcs (
                    save_id, name, identity, power_desc, affinity, relationship,
                    life_status, known_by_player, personality_anchor,
                    affinity_monologue, appearance_state, notes, is_favorite, current_location
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    save_id,
                    npc.name.strip(),
                    npc.identity.strip(),
                    npc.power_desc.strip(),
                    max(-100, min(100, npc.affinity)),
                    npc.relationship.strip() or "初识",
                    npc.life_status,
                    1 if npc.known_by_player else 0,
                    npc.personality_anchor.strip(),
                    npc.affinity_monologue.strip(),
                    npc.appearance_state.strip(),
                    npc.notes.strip(),
                    auto_fav,
                    payload.current_location.strip(),
                ),
            )

        # Persist player-confirmed pre-game butterfly deduction results (V0.0.4 Item 13)
        for eu in payload.pregame_event_updates:
            if not isinstance(eu, dict):
                continue
            ekey = str(eu.get("event_key") or "").strip()
            etitle = str(eu.get("title") or "").strip()
            est = str(eu.get("status") or "diverged").strip()
            eact = str(eu.get("actual_outcome") or "").strip()
            if est not in ("canon", "diverged", "cancelled") or not eact:
                continue
            row_ev = None
            if ekey:
                row_ev = conn.execute(
                    "SELECT id FROM world_events WHERE save_id = ? AND event_key = ?",
                    (save_id, ekey),
                ).fetchone()
            if row_ev is None and etitle:
                row_ev = conn.execute(
                    "SELECT id FROM world_events WHERE save_id = ? AND title = ?",
                    (save_id, etitle),
                ).fetchone()
            if row_ev is not None:
                conn.execute(
                    "UPDATE world_events SET status = ?, actual_outcome = ? WHERE id = ?",
                    (est, eact, row_ev["id"]),
                )

        for bf in payload.pregame_butterflies:
            if not isinstance(bf, dict):
                continue
            truth = str(bf.get("world_truth") or "").strip()
            if not truth:
                continue
            cause = str(bf.get("cause") or payload.pregame_backstory[:80] or "开局前史干预").strip()
            rumor = str(bf.get("rumor_text") or "").strip()
            known = 1 if bf.get("known_by_player", True) else 0
            conn.execute(
                """
                INSERT INTO butterfly_logs (save_id, trigger_turn, cause, world_truth, rumor_text, known_by_player)
                VALUES (?, 0, ?, ?, ?, ?)
                """,
                (save_id, cause, truth, rumor, known),
            )
            dup_hem = conn.execute(
                "SELECT 1 FROM memory_summaries WHERE save_id = ? AND memory_type = 'HEM' AND summary_text = ?",
                (save_id, truth),
            ).fetchone()
            if not dup_hem:
                conn.execute(
                    """
                    INSERT INTO memory_summaries (
                        save_id, start_turn, end_turn, summary_text, memory_type, event_date, location
                    ) VALUES (?, 0, 0, ?, 'HEM', ?, ?)
                    """,
                    (save_id, truth, payload.current_date.strip(), payload.current_location.strip()),
                )

        for npco in payload.pregame_npc_overrides:
            if not isinstance(npco, dict):
                continue
            nname = str(npco.get("name") or "").strip()
            if not nname:
                continue
            life_st = str(npco.get("life_status") or "alive")
            if life_st not in ("alive", "injured", "missing", "dead"):
                life_st = "alive"
            existing_n = conn.execute(
                "SELECT id, notes FROM npcs WHERE save_id = ? AND name = ?",
                (save_id, nname),
            ).fetchone()
            note_txt = str(npco.get("notes") or "").strip()
            if existing_n is not None:
                merged_n = (str(existing_n["notes"] or "") + "\n" + note_txt).strip()
                conn.execute(
                    """
                    UPDATE npcs
                    SET identity = CASE WHEN ? != '' THEN ? ELSE identity END,
                        power_desc = CASE WHEN ? != '' THEN ? ELSE power_desc END,
                        life_status = ?,
                        relationship = CASE WHEN ? != '' THEN ? ELSE relationship END,
                        current_location = CASE WHEN ? != '' THEN ? ELSE current_location END,
                        notes = ?
                    WHERE id = ?
                    """,
                    (
                        str(npco.get("identity") or ""), str(npco.get("identity") or ""),
                        str(npco.get("power_desc") or ""), str(npco.get("power_desc") or ""),
                        life_st,
                        str(npco.get("relationship") or ""), str(npco.get("relationship") or ""),
                        str(npco.get("current_location") or ""), str(npco.get("current_location") or ""),
                        merged_n,
                        existing_n["id"],
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO npcs (
                        save_id, name, identity, power_desc, affinity, relationship,
                        life_status, known_by_player, notes, current_location
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        save_id,
                        nname,
                        str(npco.get("identity") or ""),
                        str(npco.get("power_desc") or ""),
                        max(-100, min(100, int(npco.get("affinity") or 0))),
                        str(npco.get("relationship") or "未识"),
                        life_st,
                        1 if npco.get("known_by_player", False) else 0,
                        note_txt,
                        str(npco.get("current_location") or ""),
                    ),
                )

        row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
    return row_to_save(row)


@router.get("/{save_id}", response_model=SaveResponse)
def get_save(save_id: int) -> SaveResponse:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="存档不存在")
    return row_to_save(row)


@router.get("/{save_id}/state", response_model=SaveFullStateResponse)
def get_save_state(save_id: int) -> SaveFullStateResponse:
    with db_session() as conn:
        return load_save_full_state(conn, save_id)


@router.patch("/{save_id}/avatar", response_model=AvatarConfig)
def update_avatar(save_id: int, avatar: AvatarConfig) -> AvatarConfig:
    """Cosmetic edits must not normalize world, inventory or mod state."""
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT c.id, c.avatar_config_json FROM characters c JOIN saves s ON s.id = c.save_id WHERE s.id = ?",
            (save_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="角色或存档不存在")
        existing = _safe_json_loads(row["avatar_config_json"], {})
        updated = AvatarConfig.model_validate({
            **(existing if isinstance(existing, dict) else {}),
            **avatar.model_dump(exclude_unset=True),
        })
        conn.execute("UPDATE characters SET avatar_config_json = ? WHERE id = ?",
                     (updated.model_dump_json(), row["id"]))
        return updated


@router.patch("/{save_id}/settings", response_model=SaveResponse)
def patch_save_settings(save_id: int, payload: SaveSettingsPatchRequest) -> SaveResponse:
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="存档不存在")
        new_danmaku = (
            (1 if payload.enable_danmaku else 0)
            if payload.enable_danmaku is not None
            else int(row["enable_danmaku"])
        )
        new_fog = (
            (1 if payload.fog_of_war else 0)
            if payload.fog_of_war is not None
            else int(row["fog_of_war"])
        )
        new_dir = payload.director_intensity or row["director_intensity"]
        if payload.director_intensity == "sandbox":
            conn.execute("UPDATE director_outlines SET last_director_cue='', stagnation_counter=0 WHERE save_id=?",
                         (save_id,))
        new_pov = payload.narrative_pov or (row["narrative_pov"] if "narrative_pov" in row.keys() else "second")
        new_style = (
            payload.writing_style
            if payload.writing_style is not None
            else (row["writing_style"] if "writing_style" in row.keys() else "douluo_canon")
        )
        rkeys = row.keys()
        new_style_custom = (
            payload.writing_style_custom
            if payload.writing_style_custom is not None
            else (row["writing_style_custom"] if "writing_style_custom" in rkeys else "")
        )
        new_wc = (
            payload.target_word_count
            if payload.target_word_count is not None
            else (row["target_word_count"] if "target_word_count" in rkeys else "standard")
        )
        new_wc_min = (
            payload.custom_word_min
            if payload.custom_word_min is not None
            else (int(row["custom_word_min"]) if "custom_word_min" in rkeys and row["custom_word_min"] else 1200)
        )
        new_wc_max = (
            payload.custom_word_max
            if payload.custom_word_max is not None
            else (int(row["custom_word_max"]) if "custom_word_max" in rkeys and row["custom_word_max"] else 2000)
        )
        new_cot_depth = (
            payload.cot_depth
            if payload.cot_depth is not None
            else (str(row["cot_depth"]) if "cot_depth" in rkeys and row["cot_depth"] else "deep")
        )
        new_dw = (
            (1 if payload.divine_watch_enabled else 0)
            if payload.divine_watch_enabled is not None
            else (int(row["divine_watch_enabled"]) if "divine_watch_enabled" in rkeys else 1)
        )
        conn.execute(
            """
            UPDATE saves
            SET enable_danmaku = ?, fog_of_war = ?, director_intensity = ?,
                narrative_pov = ?, writing_style = ?, writing_style_custom = ?,
                target_word_count = ?, custom_word_min = ?, custom_word_max = ?,
                cot_depth = ?, divine_watch_enabled = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                new_danmaku,
                new_fog,
                new_dir,
                new_pov,
                new_style,
                new_style_custom,
                new_wc,
                new_wc_min,
                new_wc_max,
                new_cot_depth,
                new_dw,
                save_id,
            ),
        )
        updated = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
    return row_to_save(updated)


@router.patch("/{save_id}/npcs/{npc_id}/favorite", response_model=NpcResponse)
def toggle_npc_favorite(save_id: int, npc_id: int, payload: NpcFavoritePatchRequest) -> NpcResponse:
    """Star or unstar an NPC for background living-world tracking (respects manual unstar)."""
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT * FROM npcs WHERE id = ? AND save_id = ?",
            (npc_id, save_id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="NPC 不存在")
        is_fav = 1 if payload.is_favorite else 0
        locked = 0 if payload.is_favorite else 1
        conn.execute(
            "UPDATE npcs SET is_favorite = ?, favorite_locked = ? WHERE id = ?",
            (is_fav, locked, npc_id),
        )
        updated = conn.execute("SELECT * FROM npcs WHERE id = ?", (npc_id,)).fetchone()
    return row_to_npc(updated)


@router.delete("/{save_id}/quests/{quest_key}", response_model=SaveResponse)
def delete_quest(save_id: int, quest_key: str) -> SaveResponse:
    """Manually remove a quest from the active quest list by id or title."""
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="存档不存在")
        raw_quests = _safe_json_loads(row["quests_json"], [])
        filtered = [
            q
            for q in raw_quests
            if isinstance(q, dict) and str(q.get("id") or "") != quest_key and str(q.get("title") or "") != quest_key
        ]
        conn.execute(
            "UPDATE saves SET quests_json = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (json.dumps(filtered, ensure_ascii=False), save_id),
        )
        updated = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
    return row_to_save(updated)


@router.post("/{save_id}/rumors/read", response_model=SaveResponse)
def mark_rumors_read(save_id: int) -> SaveResponse:
    """Mark all 《斗罗风闻报》 entries as read."""
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="存档不存在")
        raw_rumors = _safe_json_loads(row["rumors_json"], [])
        if isinstance(raw_rumors, list):
            for r in raw_rumors:
                if isinstance(r, dict):
                    r["is_new"] = False
        conn.execute(
            "UPDATE saves SET rumors_json = ? WHERE id = ?",
            (json.dumps(raw_rumors, ensure_ascii=False), save_id),
        )
        updated = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
    return row_to_save(updated)


@router.delete("/{save_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_save(save_id: int) -> Response:
    with db_session() as conn:
        cursor = conn.execute("DELETE FROM saves WHERE id = ?", (save_id,))
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="存档不存在")
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.get("/{save_id}/messages", response_model=list[MessageResponse])
def get_save_messages(save_id: int) -> list[MessageResponse]:
    with db_session() as conn:
        exists = conn.execute("SELECT 1 FROM saves WHERE id = ?", (save_id,)).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail="存档不存在")
        return load_save_messages_list(conn, save_id)


@router.get("/{save_id}/messages/page", response_model=MessagePage)
def get_message_page(save_id: int, limit: int = Query(32, ge=1, le=100),
                     before_id: int | None = Query(None, ge=1)) -> MessagePage:
    with db_session() as conn:
        if not conn.execute("SELECT 1 FROM saves WHERE id=?", (save_id,)).fetchone():
            raise HTTPException(404, "存档不存在")
        items = load_save_messages_list(conn, save_id, limit=limit+1, before_id=before_id)
        return MessagePage(messages=items[-limit:], has_more=len(items) > limit)


@router.get("/{save_id}/messages/{message_id}", response_model=MessageResponse)
def get_one_message(save_id: int, message_id: int) -> MessageResponse:
    with db_session() as conn:
        items = load_save_messages_list(conn, save_id, message_id=message_id)
        if not items:
            raise HTTPException(404, "消息不存在")
        return items[0]

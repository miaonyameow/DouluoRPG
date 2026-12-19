"""Save and character mapping, reads and writes within a caller-owned transaction."""
from __future__ import annotations

import json
import sqlite3
from typing import Any
from fastapi import HTTPException

from app.mods.registry import merge_douluo_overrides, normalize_all_mod_states
from app.schemas.character import (
    AvatarConfig, CategorizedInventory, CharacterCreatePayload, CharacterProfile,
    CharacterResponse, DouluoState, SoulBoneItem, SpecialTalentItem,
)
from app.schemas.game import (
    FactionDynamicItem, NearbyLocationItem, NpcResponse, QuestItem, RumorItem,
    SaveFullStateResponse, SaveResponse,
)
from app.services.snapshot_service import capture_full_snapshot_envelope
from app.services.state_validator import normalize_douluo_state
from app.services.world_simulator import MAX_ACTIVE_RUMORS, prune_rumors


def _safe_json_loads(raw: str | None, default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default


def row_to_save(row: sqlite3.Row) -> SaveResponse:
    keys = row.keys()
    raw_quests = _safe_json_loads(row["quests_json"], []) if "quests_json" in keys else []
    raw_nearby = _safe_json_loads(row["nearby_locations_json"], []) if "nearby_locations_json" in keys else []
    raw_factions = _safe_json_loads(row["faction_dynamics_json"], []) if "faction_dynamics_json" in keys else []
    raw_rumors = _safe_json_loads(row["rumors_json"], []) if "rumors_json" in keys else []
    raw_enabled_mods = _safe_json_loads(row["enabled_mods_json"], []) if "enabled_mods_json" in keys else []
    enabled_mods = [str(m) for m in raw_enabled_mods if isinstance(m, str)] if isinstance(raw_enabled_mods, list) else []

    quests: list[QuestItem] = []
    if isinstance(raw_quests, list):
        for q in raw_quests:
            if isinstance(q, dict) and q.get("title"):
                try:
                    qi = QuestItem.model_validate(q)
                    if qi.status == "active":
                        quests.append(qi)
                except Exception:
                    pass

    nearby_locations: list[NearbyLocationItem] = []
    if isinstance(raw_nearby, list):
        for loc in raw_nearby:
            if isinstance(loc, dict) and loc.get("name"):
                try:
                    nearby_locations.append(NearbyLocationItem.model_validate(loc))
                except Exception:
                    pass

    faction_dynamics: list[FactionDynamicItem] = []
    if isinstance(raw_factions, list):
        for fd in raw_factions:
            if isinstance(fd, dict) and fd.get("faction"):
                try:
                    item = FactionDynamicItem.model_validate(fd)
                    if item.known_by_player or not row["fog_of_war"]:
                        faction_dynamics.append(item)
                except Exception:
                    pass

    rumors: list[RumorItem] = []
    if isinstance(raw_rumors, list):
        pruned_raw = prune_rumors(
            [rm for rm in raw_rumors if isinstance(rm, dict) and rm.get("title")],
            str(row["current_date"] or ""),
            str(row["era"] or "douluo_1"),
            max_items=MAX_ACTIVE_RUMORS,
        )
        for rm in pruned_raw:
            try:
                rumors.append(RumorItem.model_validate(rm))
            except Exception:
                pass

    pov_raw = str(row["narrative_pov"]) if "narrative_pov" in keys and row["narrative_pov"] else "second"
    if pov_raw not in ("first", "second", "third"):
        pov_raw = "second"

    wc_raw = str(row["target_word_count"]) if "target_word_count" in keys and row["target_word_count"] else "standard"
    if wc_raw not in ("compact", "standard", "rich", "epic", "custom"):
        wc_raw = "standard"

    cot_raw = str(row["cot_depth"]) if "cot_depth" in keys and row["cot_depth"] else "deep"
    if cot_raw not in ("compact", "deep", "ultra"):
        cot_raw = "deep"

    return SaveResponse(
        id=row["id"],
        name=row["name"],
        era=row["era"],
        current_date=row["current_date"],
        time_of_day=row["time_of_day"] if "time_of_day" in keys else "正午",
        season=row["season"] if "season" in keys else "春季",
        weather=row["weather"] if "weather" in keys else "晴朗",
        current_location=row["current_location"],
        scene_summary=row["scene_summary"],
        quests=quests,
        nearby_locations=nearby_locations,
        faction_dynamics=faction_dynamics,
        rumors=rumors,
        director_intensity=row["director_intensity"],
        fog_of_war=bool(row["fog_of_war"]),
        enable_danmaku=bool(row["enable_danmaku"]) if "enable_danmaku" in keys else True,
        narrative_pov=pov_raw,  # type: ignore[arg-type]
        writing_style=str(row["writing_style"]) if "writing_style" in keys and row["writing_style"] else "douluo_canon",
        writing_style_custom=str(row["writing_style_custom"]) if "writing_style_custom" in keys and row["writing_style_custom"] else "",
        target_word_count=wc_raw,  # type: ignore[arg-type]
        custom_word_min=int(row["custom_word_min"]) if "custom_word_min" in keys and row["custom_word_min"] else 1200,
        custom_word_max=int(row["custom_word_max"]) if "custom_word_max" in keys and row["custom_word_max"] else 2000,
        cot_depth=cot_raw,  # type: ignore[arg-type]
        pending_critique_directive=str(row["pending_critique_directive"]) if "pending_critique_directive" in keys and row["pending_critique_directive"] else "",
        divine_watch_enabled=bool(row["divine_watch_enabled"]) if "divine_watch_enabled" in keys else True,
        pregame_backstory=str(row["pregame_backstory"]) if "pregame_backstory" in keys and row["pregame_backstory"] else "",
        opening_pitch=str(row["opening_pitch"]) if "opening_pitch" in keys and row["opening_pitch"] else "",
        enabled_mods=enabled_mods,
        active_preset_id=row["active_preset_id"],
        current_turn=row["current_turn"],
        updated_at=row["updated_at"],
    )


def row_to_character(row: sqlite3.Row, enabled_mods: list[str] | None = None) -> CharacterResponse:
    keys = row.keys()
    status_tags = _safe_json_loads(row["status_tags_json"], [])
    douluo_raw = _safe_json_loads(row["douluo_state_json"], {})
    mod_states_raw = _safe_json_loads(row["mod_states_json"], {}) if "mod_states_json" in keys else {}
    cat_inv_raw = (
        _safe_json_loads(row["categorized_inventory_json"], {})
        if "categorized_inventory_json" in keys
        else {}
    )
    profile_raw = _safe_json_loads(row["profile_json"], {}) if "profile_json" in keys else {}
    raw_talents = _safe_json_loads(row["special_talents_json"], []) if "special_talents_json" in keys else []
    avatar_raw = _safe_json_loads(row["avatar_config_json"], {}) if "avatar_config_json" in keys else {}
    raw_bones = _safe_json_loads(row["soul_bones_json"], []) if "soul_bones_json" in keys else []

    special_talents: list[SpecialTalentItem] = []
    if isinstance(raw_talents, list):
        for item in raw_talents:
            if isinstance(item, dict) and item.get("name"):
                try:
                    special_talents.append(SpecialTalentItem.model_validate(item))
                except Exception:
                    pass

    soul_bones: list[SoulBoneItem] = []
    if isinstance(raw_bones, list):
        for item in raw_bones:
            if isinstance(item, dict) and item.get("name"):
                try:
                    soul_bones.append(SoulBoneItem.model_validate(item))
                except Exception:
                    pass

    active_mods = list(enabled_mods or [])
    mod_states = mod_states_raw if isinstance(mod_states_raw, dict) else {}

    temp_char = CharacterCreatePayload(
        name=row["name"],
        title=row["title"],
        long_lore=row["long_lore"],
        profile=CharacterProfile.model_validate(profile_raw or {}),
        avatar_config=AvatarConfig.model_validate(avatar_raw or {}),
        soul_bones=soul_bones,
        special_talents=special_talents,
        status_tags=status_tags if isinstance(status_tags, list) else [],
        enable_douluo=bool(row["enable_douluo"]),
        douluo_state=DouluoState.model_validate(douluo_raw or {}),
        mod_states=mod_states,
        gold_coins=int(row["gold_coins"]) if "gold_coins" in keys else 0,
        categorized_inventory=CategorizedInventory.model_validate(cat_inv_raw or {}),
    )
    if active_mods:
        temp_char.mod_states = normalize_all_mod_states(active_mods, temp_char.mod_states, temp_char)
    override = merge_douluo_overrides(active_mods, temp_char, temp_char.mod_states)
    temp_char.douluo_state = normalize_douluo_state(temp_char.douluo_state, override)
    if active_mods:
        temp_char.mod_states = normalize_all_mod_states(active_mods, temp_char.mod_states, temp_char)

    return CharacterResponse(
        id=row["id"],
        save_id=row["save_id"],
        **temp_char.model_dump(),
    )


def row_to_npc(row: sqlite3.Row) -> NpcResponse:
    keys = row.keys()
    relations = _safe_json_loads(row["relations_json"], []) if "relations_json" in keys else []
    return NpcResponse(
        id=row["id"],
        save_id=row["save_id"],
        name=row["name"],
        identity=row["identity"],
        power_desc=row["power_desc"],
        affinity=row["affinity"],
        relationship=row["relationship"],
        life_status=row["life_status"],
        known_by_player=bool(row["known_by_player"]),
        personality_anchor=row["personality_anchor"] if "personality_anchor" in keys else "",
        affinity_monologue=row["affinity_monologue"] if "affinity_monologue" in keys else "",
        relations=relations if isinstance(relations, list) else [],
        appearance_state=row["appearance_state"] if "appearance_state" in keys else "",
        notes=row["notes"],
        is_favorite=bool(row["is_favorite"]) if "is_favorite" in keys else False,
        favorite_locked=bool(row["favorite_locked"]) if "favorite_locked" in keys else False,
        current_location=row["current_location"] if "current_location" in keys else "",
        current_activity=row["current_activity"] if "current_activity" in keys else "",
        activity_updated_at=row["activity_updated_at"] if "activity_updated_at" in keys else "",
    )


def ensure_character_row(conn: sqlite3.Connection, save_id: int, save_name: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM characters WHERE save_id = ?", (save_id,)).fetchone()
    if row is not None:
        return row
    default_char = CharacterCreatePayload(name=save_name or "无名旅者")
    default_char.douluo_state = normalize_douluo_state(default_char.douluo_state)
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
            default_char.name,
            default_char.title,
            default_char.long_lore,
            default_char.profile.model_dump_json(),
            default_char.avatar_config.model_dump_json(),
            json.dumps([b.model_dump() for b in default_char.soul_bones], ensure_ascii=False),
            json.dumps([t.model_dump() for t in default_char.special_talents], ensure_ascii=False),
            json.dumps(default_char.status_tags, ensure_ascii=False),
            1 if default_char.enable_douluo else 0,
            default_char.douluo_state.model_dump_json(),
            json.dumps(default_char.mod_states, ensure_ascii=False),
            default_char.gold_coins,
            default_char.categorized_inventory.model_dump_json(),
        ),
    )
    return conn.execute("SELECT * FROM characters WHERE save_id = ?", (save_id,)).fetchone()


def load_save_full_state(conn: sqlite3.Connection, save_id: int) -> SaveFullStateResponse:
    save_row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
    if save_row is None:
        raise HTTPException(status_code=404, detail="存档不存在")
    save_resp = row_to_save(save_row)
    char_row = ensure_character_row(conn, save_id, save_row["name"])
    npc_rows = conn.execute("SELECT * FROM npcs WHERE save_id = ? ORDER BY is_favorite DESC, affinity DESC, id ASC", (save_id,)).fetchall()
    from app.mods.safety import dependencies
    save_resp.required_mods = dependencies(save_resp.enabled_mods, _safe_json_loads(char_row["mod_states_json"], {}))
    readonly = any(x["error"] for x in save_resp.required_mods)
    return SaveFullStateResponse(
        save=save_resp,
        character=row_to_character(char_row, [] if readonly else save_resp.enabled_mods),
        npcs=[row_to_npc(r) for r in npc_rows],
    )


def build_full_state_snapshot(conn: sqlite3.Connection, save_id: int) -> dict[str, Any]:
    """Capture compressed v2 full-table state snapshot across all per-save tables."""
    return capture_full_snapshot_envelope(conn, save_id)


def persist_character(conn: sqlite3.Connection, save_id: int, char: CharacterCreatePayload) -> None:
    conn.execute(
        """
        UPDATE characters
        SET name = ?, title = ?, long_lore = ?, profile_json = ?, avatar_config_json = ?, soul_bones_json = ?,
            special_talents_json = ?, status_tags_json = ?, enable_douluo = ?, douluo_state_json = ?,
            mod_states_json = ?,
            gold_coins = ?, categorized_inventory_json = ?
        WHERE save_id = ?
        """,
        (
            char.name.strip() or "无名旅者",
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
            save_id,
        ),
    )

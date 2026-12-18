"""Update NPC records, knowledge and scene time in the settlement transaction."""
from __future__ import annotations

import sqlite3

from app.services.style_presets import should_auto_favorite_npc
from app.services.world_simulator import advance_scene_world
from app.services.npc_mind import apply_social
from app.services.world_news import ordinal
from app.schemas.character import StateClerkOutput
from app.schemas.game import SaveResponse


def update_npcs(conn: sqlite3.Connection, save_id: int, save: SaveResponse,
                clerk_out: StateClerkOutput, turn_index: int, narrative_text: str) -> tuple[str, str]:
    effective_date = clerk_out.current_date or save.current_date
    effective_loc = clerk_out.current_location or save.current_location
    from app.services.living import load
    from app.services.lives import options
    policy=options(load(conn,save_id))
    for npc_u in clerk_out.npc_updates:
        if npc_u.life_status=="dead" and not policy["允许死亡"]:
            npc_u.life_status="injured"
        name = npc_u.name.strip()
        if not name:
            continue
        existing = conn.execute(
            "SELECT * FROM npcs WHERE save_id = ? AND name = ?",
            (save_id, name),
        ).fetchone()
        if existing and existing["life_status"]=="dead":
            npc_u.life_status="dead"
        elif existing and npc_u.life_status=="dead" and (existing["is_favorite"] or existing["affinity"]>=20):
            import re
            if not any(name in line and re.search("牺牲|断气|死去|身亡|战死|殒命|去世|陨落|丧命",line)
                       for line in re.split("[。！？]",narrative_text)):
                npc_u.life_status="injured"
        if existing is None:
            affinity = max(-100, min(100, npc_u.affinity_delta))
            rel = npc_u.relationship or "初识"
            auto_fav = 1 if should_auto_favorite_npc(save.era, name, rel, affinity, False) else 0
            npc_loc = (npc_u.current_location or effective_loc or "").strip()
            npc_act = (npc_u.current_activity or "").strip()
            conn.execute(
                """
                INSERT INTO npcs (
                    save_id, name, identity, power_desc, affinity, relationship,
                    life_status, known_by_player, personality_anchor,
                    affinity_monologue, appearance_state, notes,
                    is_favorite, favorite_locked, current_location, current_activity, activity_updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?, 0, ?, ?, ?)
                """,
                (
                    save_id,
                    name,
                    npc_u.identity or "",
                    npc_u.power_desc or "",
                    affinity,
                    rel,
                    npc_u.life_status or "alive",
                    npc_u.personality_anchor or "",
                    npc_u.affinity_monologue or "",
                    npc_u.appearance_state or "",
                    npc_u.notes or "",
                    auto_fav,
                    npc_loc,
                    npc_act,
                    effective_date if (npc_loc or npc_act) else "",
                ),
            )
        else:
            new_affinity = max(-100, min(100, int(existing["affinity"]) + npc_u.affinity_delta))
            new_rel = npc_u.relationship or str(existing["relationship"] or "初识")
            ekeys = existing.keys()
            cur_fav = bool(existing["is_favorite"]) if "is_favorite" in ekeys else False
            fav_locked = bool(existing["favorite_locked"]) if "favorite_locked" in ekeys else False
            next_fav = 1 if (cur_fav or should_auto_favorite_npc(save.era, name, new_rel, new_affinity, fav_locked)) else 0
            conn.execute(
                """
                UPDATE npcs
                SET identity = COALESCE(?, identity),
                    power_desc = COALESCE(?, power_desc),
                    affinity = ?,
                    relationship = COALESCE(?, relationship),
                    life_status = COALESCE(?, life_status),
                    personality_anchor = COALESCE(?, personality_anchor),
                    affinity_monologue = COALESCE(?, affinity_monologue),
                    appearance_state = COALESCE(?, appearance_state),
                    notes = COALESCE(?, notes),
                    is_favorite = ?,
                    current_location = COALESCE(?, current_location),
                    current_activity = COALESCE(?, current_activity),
                    activity_updated_at = CASE WHEN ? IS NOT NULL OR ? IS NOT NULL THEN ? ELSE activity_updated_at END
                WHERE id = ?
                """,
                (
                    npc_u.identity,
                    npc_u.power_desc,
                    new_affinity,
                    npc_u.relationship,
                    npc_u.life_status,
                    npc_u.personality_anchor,
                    npc_u.affinity_monologue,
                    npc_u.appearance_state,
                    npc_u.notes,
                    next_fav,
                    npc_u.current_location,
                    npc_u.current_activity,
                    npc_u.current_location,
                    npc_u.current_activity,
                    effective_date,
                    existing["id"],
                ),
            )

    before = ordinal(save.current_date, save.era)
    after = ordinal(effective_date, save.era)
    days = max(0, after - before) if before is not None and after is not None else 0
    apply_social(conn, save_id, clerk_out.npc_insights, day_delta=days, date=effective_date,
                 turn=turn_index, narrative=narrative_text, scene=effective_loc,
                 occupied={u.name for u in clerk_out.npc_updates if u.current_activity})
    advance_scene_world(conn, save_id, date=effective_date, era=save.era,
                        advance_events=days > 0 and not policy["等待主角"] and not clerk_out.major_intervention_flag)
    from app.services.living import tick
    tick(conn,save_id,effective_date,days,turn_index)
    return effective_date, effective_loc

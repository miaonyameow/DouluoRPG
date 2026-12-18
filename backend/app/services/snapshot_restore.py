"""Restore legacy and current snapshots within the rewind transaction."""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from app.schemas.character import CharacterCreatePayload
from app.services.divine_watch_service import rollback_divine_watch_to_turn
from app.services.snapshot_service import is_v2_snapshot, restore_v2_snapshot
from app.services.save_state import persist_character


def restore_snapshot_to_db(
    conn: sqlite3.Connection,
    save_id: int,
    snapshot: dict[str, Any],
    restored_turn: int,
) -> None:
    """Losslessly restore per-save tables from either a v2 full-table snapshot or a legacy v1 snapshot."""
    if is_v2_snapshot(snapshot):
        restore_v2_snapshot(conn, save_id, snapshot, restored_turn)
        return

    conn.execute("UPDATE saves SET news_queue_json='[]' WHERE id=?", (save_id,))
    # Legacy v1 snapshot restore (for turns recorded prior to v2 full-table snapshots)
    save_data = snapshot.get("save")
    if isinstance(save_data, dict):
        quests_json = json.dumps(save_data.get("quests", []), ensure_ascii=False)
        nearby_json = json.dumps(save_data.get("nearby_locations", []), ensure_ascii=False)
        factions_json = json.dumps(save_data.get("faction_dynamics", []), ensure_ascii=False)
        rumors_json = (
            json.dumps(save_data.get("rumors", []), ensure_ascii=False)
            if "rumors" in save_data
            else None
        )
        enabled_mods_json = (
            json.dumps(save_data.get("enabled_mods", []), ensure_ascii=False)
            if "enabled_mods" in save_data
            else None
        )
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
                nearby_locations_json = ?,
                faction_dynamics_json = ?,
                rumors_json = COALESCE(?, rumors_json),
                enabled_mods_json = COALESCE(?, enabled_mods_json),
                current_turn = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                save_data.get("current_date"),
                save_data.get("time_of_day"),
                save_data.get("season"),
                save_data.get("weather"),
                save_data.get("current_location"),
                save_data.get("scene_summary"),
                quests_json,
                nearby_json,
                factions_json,
                rumors_json,
                enabled_mods_json,
                restored_turn,
                save_id,
            ),
        )
    else:
        conn.execute(
            "UPDATE saves SET current_turn = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (restored_turn, save_id),
        )

    # Restore Divine Watch state (exact snapshot if present, or turn-based rollback for legacy snapshots)
    if "divine_watch_json" in snapshot and isinstance(snapshot.get("divine_watch_json"), str):
        conn.execute(
            "UPDATE saves SET divine_watch_json = ? WHERE id = ?",
            (snapshot["divine_watch_json"], save_id),
        )
    else:
        dw_row = conn.execute("SELECT divine_watch_json FROM saves WHERE id = ?", (save_id,)).fetchone()
        if dw_row is not None and dw_row["divine_watch_json"]:
            rolled_dw = rollback_divine_watch_to_turn(str(dw_row["divine_watch_json"]), restored_turn)
            conn.execute(
                "UPDATE saves SET divine_watch_json = ? WHERE id = ?",
                (rolled_dw, save_id),
            )

    # Legacy v1 best-effort cleanup for butterfly logs & post-turn HEMs
    conn.execute(
        "DELETE FROM butterfly_logs WHERE save_id = ? AND trigger_turn > ?",
        (save_id, restored_turn),
    )
    conn.execute(
        "DELETE FROM memory_summaries WHERE save_id = ? AND start_turn > ?",
        (save_id, restored_turn),
    )

    char_data = snapshot.get("character")
    if isinstance(char_data, dict):
        clean_char = {k: v for k, v in char_data.items() if k not in ("id", "save_id")}
        char_payload = CharacterCreatePayload.model_validate(clean_char)
        persist_character(conn, save_id, char_payload)

    npcs_data = snapshot.get("npcs")
    if isinstance(npcs_data, list):
        conn.execute("DELETE FROM npcs WHERE save_id = ?", (save_id,))
        for n in npcs_data:
            if not isinstance(n, dict) or not n.get("name"):
                continue
            conn.execute(
                """
                INSERT INTO npcs (
                    save_id, name, identity, power_desc, affinity, relationship,
                    life_status, known_by_player, personality_anchor,
                    affinity_monologue, relations_json, appearance_state, notes,
                    is_favorite, favorite_locked, current_location, current_activity, activity_updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    save_id,
                    str(n.get("name", "")),
                    str(n.get("identity", "")),
                    str(n.get("power_desc", "")),
                    max(-100, min(100, int(n.get("affinity", 0)))),
                    str(n.get("relationship", "初识")),
                    str(n.get("life_status", "alive")),
                    1 if n.get("known_by_player", True) else 0,
                    str(n.get("personality_anchor", "")),
                    str(n.get("affinity_monologue", "")),
                    json.dumps(n.get("relations", []), ensure_ascii=False),
                    str(n.get("appearance_state", "")),
                    str(n.get("notes", "")),
                    1 if n.get("is_favorite", False) else 0,
                    1 if n.get("favorite_locked", False) else 0,
                    str(n.get("current_location", "")),
                    str(n.get("current_activity", "")),
                    str(n.get("activity_updated_at", "")),
                ),
            )

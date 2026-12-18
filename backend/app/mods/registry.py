from __future__ import annotations

import importlib
from functools import lru_cache
import json
import sqlite3
from copy import deepcopy
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.mods.base import DivineContext, GameMod
from app.schemas.mod import DouluoRuleOverride, ModManifest, ModPromptInjection

if TYPE_CHECKING:
    from app.schemas.character import CharacterCreatePayload

MODS_DIR = Path(__file__).resolve().parent
_MOD_REGISTRY: dict[str, GameMod] = {}
_DISCOVERED = False


def discover_mods(force_reload: bool = False) -> dict[str, GameMod]:
    """Auto-discover all MOD packages in `backend/app/mods/<mod_id>/mod.py`."""
    global _DISCOVERED
    if _DISCOVERED and not force_reload:
        return _MOD_REGISTRY

    if force_reload:
        _MOD_REGISTRY.clear()

    for entry in sorted(MODS_DIR.iterdir(), key=lambda p: p.name):
        if not entry.is_dir():
            continue
        if entry.name.startswith("_") or entry.name == "__pycache__":
            continue
        mod_file = entry / "mod.py"
        if not mod_file.is_file():
            continue
        module_name = f"app.mods.{entry.name}.mod"
        try:
            module = importlib.import_module(module_name)
            if force_reload:
                module = importlib.reload(module)
            instance = getattr(module, "MOD", None)
            if instance is None and hasattr(module, "get_mod"):
                instance = module.get_mod()
            if isinstance(instance, GameMod):
                _MOD_REGISTRY[instance.manifest.id] = instance
        except Exception as exc:
            print(f"[MOD Registry] Failed to load MOD '{entry.name}': {exc}")

    _DISCOVERED = True
    return _MOD_REGISTRY


def list_mods() -> list[GameMod]:
    return list(discover_mods().values())


def get_mod(mod_id: str) -> GameMod | None:
    return discover_mods().get(mod_id)


def list_manifests() -> list[ModManifest]:
    hooks = ("initial_state", "pregame_override", "canon_aliases", "divine_context",
             "starter_items", "starter_talent", "on_enable", "on_disable", "on_world_tick",
             "on_save_db_seed", "handle_action", "apply_state_patch", "migrate_state")
    return [
        mod.manifest.model_copy(update={"capabilities": sorted(
            set(mod.manifest.capabilities) |
            {name for name in hooks if getattr(type(mod), name) is not getattr(GameMod, name)}
        )})
        for mod in list_mods()
    ]


def active_mods(ids: list[str] | None) -> list[GameMod]:
    return [mod for mid in dict.fromkeys(ids or []) if (mod := get_mod(mid)) is not None]


def canon_aliases(ids: list[str] | None, era: str) -> dict[str, str]:
    aliases = {}
    for mod in active_mods(ids):
        for original, alias in mod.canon_aliases(era).items():
            aliases.setdefault(original, alias)
    return aliases


def apply_aliases(text: str, aliases: dict[str, str]) -> str:
    for original, alias in aliases.items():
        text = text.replace(original, alias)
    return text


def divine_context(ids: list[str], states: dict[str, Any]) -> DivineContext:
    result = DivineContext()
    for mod in active_mods(ids):
        state = states.get(mod.manifest.id) if isinstance(states, dict) else None
        ctx = mod.divine_context(mod.upgrade(state or {}))
        result.shield |= ctx.shield
        result.notes.extend(ctx.notes)
        result.facts.update(ctx.facts)
    return result


def validate_mod_combination(mod_ids: list[str]) -> list[str]:
    """Return a list of validation error strings for unknown or hard-conflicting MOD IDs."""
    reg = discover_mods()
    errors: list[str] = []
    unique_ids = list(dict.fromkeys(mod_ids))
    for mid in unique_ids:
        if mid not in reg:
            errors.append(f"未找到内置 MOD：{mid}")
    for mid in unique_ids:
        mod = reg.get(mid)
        if not mod:
            continue
        for conflict_id in mod.manifest.conflicts_with:
            if conflict_id in unique_ids:
                other = reg.get(conflict_id)
                other_name = other.manifest.name if other else conflict_id
                errors.append(f"MOD「{mod.manifest.name}」与「{other_name}」存在严格互斥冲突，不可同时启用")
    return errors


def get_soft_conflict_warnings(mod_ids: list[str]) -> list[str]:
    """Return non-blocking warning messages when soft-conflicting MODs are co-enabled."""
    reg = discover_mods()
    warnings: list[str] = []
    seen_pairs: set[tuple[str, str]] = set()
    unique_ids = list(dict.fromkeys(mod_ids))
    for mid in unique_ids:
        mod = reg.get(mid)
        if not mod:
            continue
        for cid in mod.manifest.soft_conflicts_with:
            if cid in unique_ids:
                pair = tuple(sorted((mid, cid)))
                if pair in seen_pairs:
                    continue
                seen_pairs.add(pair)
                other = reg.get(cid)
                other_name = other.manifest.short_name or other.manifest.name if other else cid
                note = mod.manifest.conflict_notes.get(cid, "两者机制或风格可能存在冲突，请注意体验协调。")
                warnings.append(f"⚠「{mod.manifest.short_name or mod.manifest.name}」与「{other_name}」可能冲突：{note}")
    return warnings


def normalize_all_mod_states(
    enabled_mods: list[str],
    mod_states: dict[str, dict[str, Any]],
    character: CharacterCreatePayload,
) -> dict[str, dict[str, Any]]:
    """Ensure every enabled MOD has a valid, normalized state dictionary."""
    result: dict[str, dict[str, Any]] = deepcopy(mod_states or {})
    for mid in enabled_mods:
        mod = get_mod(mid)
        if mod is None:
            continue
        raw = result.get(mid)
        if not isinstance(raw, dict):
            raw = mod.default_state()
        result[mid] = mod.prepare_state(raw, character)
    return result


def merge_douluo_overrides(
    enabled_mods: list[str],
    character: CharacterCreatePayload,
    mod_states: dict[str, dict[str, Any]],
) -> DouluoRuleOverride:
    """Merge Douluo rule overrides from all active MODs."""
    merged = DouluoRuleOverride()
    for mid in enabled_mods:
        mod = get_mod(mid)
        if mod is None:
            continue
        st = mod_states.get(mid) or mod.default_state()
        ov = mod.get_douluo_override(character, st)
        if ov is None:
            continue
        if ov.block_soul_rings:
            merged.block_soul_rings = True
            if ov.block_soul_rings_reason:
                merged.block_soul_rings_reason = ov.block_soul_rings_reason
        if ov.block_soul_bones:
            merged.block_soul_bones = True
            if ov.block_soul_bones_reason:
                merged.block_soul_bones_reason = ov.block_soul_bones_reason
        if ov.custom_bottleneck_levels is not None:
            merged.custom_bottleneck_levels = list(ov.custom_bottleneck_levels)
            merged.unlocked_bottleneck_count = ov.unlocked_bottleneck_count
            merged.bottleneck_label = ov.bottleneck_label
            merged.bottleneck_hint = ov.bottleneck_hint
    return merged


def collect_prompt_injections(
    enabled_mods: list[str],
    character: CharacterCreatePayload,
    mod_states: dict[str, dict[str, Any]],
    context: dict[str, Any],
) -> ModPromptInjection:
    """Collect prompt layer injections from all active MODs."""
    combined = ModPromptInjection()
    for mid in enabled_mods:
        mod = get_mod(mid)
        if mod is None:
            continue
        st = mod.prepare_state(mod_states.get(mid) or mod.default_state(), character)
        inj = mod.build_prompt_injection(character, st, context)
        combined.l1_rules.extend(x for x in inj.l1_rules if x.strip())
        combined.l3_lore.extend(x for x in inj.l3_lore if x.strip())
        combined.l4_status.extend(x for x in inj.l4_status if x.strip())
        combined.turn_check_items.extend(x for x in inj.turn_check_items if x.strip())
    return combined


def collect_state_clerk_specs(
    enabled_mods: list[str],
    character: CharacterCreatePayload,
    mod_states: dict[str, dict[str, Any]],
) -> tuple[str, dict[str, Any]]:
    """Collect State Clerk rules and `mod_patches` JSON schema hints from all active MODs."""
    instructions: list[str] = []
    schema_map: dict[str, Any] = {}
    for mid in enabled_mods:
        mod = get_mod(mid)
        if mod is None:
            continue
        st = mod.prepare_state(mod_states.get(mid) or mod.default_state(), character)
        text, schema_hint = mod.build_state_clerk_instruction(character, st)
        if text.strip():
            instructions.append(text.strip())
        if schema_hint:
            schema_map[mid] = schema_hint
    return "\n\n".join(instructions), schema_map


def apply_all_mod_patches(
    enabled_mods: list[str],
    character: CharacterCreatePayload,
    mod_patches: dict[str, dict[str, Any]],
    turn_context: dict[str, Any],
) -> tuple[CharacterCreatePayload, list[str]]:
    """Apply per-MOD state patches and passive turn ticks onto `character.mod_states`."""
    updated_char = character.model_copy(deep=True)
    all_warnings: list[str] = []
    states = deepcopy(updated_char.mod_states or {})

    for mid in enabled_mods:
        mod = get_mod(mid)
        if mod is None:
            continue
        cur_state = states.get(mid)
        if not isinstance(cur_state, dict):
            cur_state = mod.default_state()
        cur_state = mod.upgrade(cur_state)
        patch_for_mod = mod_patches.get(mid) if isinstance(mod_patches, dict) else {}
        if not isinstance(patch_for_mod, dict):
            patch_for_mod = {}
        updated_char, next_state, mod_warnings = mod.apply_state_patch(
            updated_char,
            cur_state,
            patch_for_mod,
            turn_context,
        )
        states[mid] = mod.prepare_state(mod.current_state(next_state), updated_char)
        updated_char.mod_states = states
        all_warnings.extend(mod_warnings)

    updated_char.mod_states = states
    return updated_char, all_warnings


def run_all_mod_world_ticks(
    enabled_mods: list[str],
    days: int,
    activity_desc: str,
    character: CharacterCreatePayload,
) -> tuple[CharacterCreatePayload, list[str]]:
    """Run deterministic `on_world_tick` across all active MODs."""
    updated_char = character.model_copy(deep=True)
    states = deepcopy(updated_char.mod_states or {})
    reports: list[str] = []
    for mid in enabled_mods:
        mod = get_mod(mid)
        if mod is None:
            continue
        cur_state = states.get(mid)
        if not isinstance(cur_state, dict):
            cur_state = mod.default_state()
        cur_state = mod.upgrade(cur_state)
        updated_char, next_state, rep = mod.on_world_tick(days, activity_desc, updated_char, cur_state)
        states[mid] = mod.prepare_state(mod.current_state(next_state), updated_char)
        updated_char.mod_states = states
        if rep.strip():
            reports.append(rep.strip())
    updated_char.mod_states = states
    return updated_char, reports


def seed_mod_initial_records(
    conn: sqlite3.Connection,
    *,
    save_id: int,
    era: str,
    mod_id: str,
    current_date: str,
    current_location: str,
    mod_state: dict[str, Any] | None = None,
) -> None:
    """Idempotently seed a MOD's initial worldbook entries, HEMs, NPCs, and DB hooks into a save."""
    mod = get_mod(mod_id)
    if mod is None:
        return
    eff_state = mod_state if isinstance(mod_state, dict) else mod.default_state()

    for wb in mod.initial_worldbook_entries(era):
        exists = conn.execute(
            "SELECT 1 FROM worldbook_entries WHERE save_id = ? AND title = ?",
            (save_id, wb.title.strip()),
        ).fetchone()
        if not exists:
            conn.execute(
                """
                INSERT INTO worldbook_entries (
                    save_id, layer, era_scope, era_visibility, title, keywords_json, content, enabled, priority
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    save_id,
                    wb.layer,
                    era,
                    wb.era_visibility,
                    wb.title.strip(),
                    json.dumps(wb.keywords, ensure_ascii=False),
                    wb.content.strip(),
                    int(wb.priority),
                ),
            )

    for hem in mod.initial_hems(era):
        exists = conn.execute(
            "SELECT 1 FROM memory_summaries WHERE save_id = ? AND memory_type = 'HEM' AND summary_text = ?",
            (save_id, hem.summary_text.strip()),
        ).fetchone()
        if not exists:
            conn.execute(
                """
                INSERT INTO memory_summaries (
                    save_id, start_turn, end_turn, summary_text, memory_type, event_date, location, event_json
                ) VALUES (?, 0, 0, ?, 'HEM', ?, ?, '{"mod_internal":true}')
                """,
                (
                    save_id,
                    hem.summary_text.strip(),
                    hem.event_date.strip() or current_date,
                    hem.location.strip() or current_location,
                ),
            )

    for npc in mod.initial_npcs_for_state(era, eff_state):
        exists = conn.execute(
            "SELECT 1 FROM npcs WHERE save_id = ? AND name = ?",
            (save_id, npc.name.strip()),
        ).fetchone()
        if not exists:
            conn.execute(
                """
                INSERT INTO npcs (
                    save_id, name, identity, power_desc, affinity, relationship,
                    life_status, known_by_player, personality_anchor,
                    affinity_monologue, appearance_state, notes, current_location
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    current_location,
                ),
            )

    mod.on_save_db_seed(conn, save_id=save_id, era=era, state=eff_state)

@lru_cache(maxsize=1)
def legacy_mod_facts() -> frozenset[str]:
    """Recognize initial rules in pre-0.1.1 saves and restored snapshots."""
    texts = set()
    for mod in list_mods():
        for era in mod.manifest.era_scope or ("douluo_1", "douluo_2", "douluo_3"):
            texts.update(item.summary_text.strip() for item in mod.initial_hems(era))
    return frozenset(texts)

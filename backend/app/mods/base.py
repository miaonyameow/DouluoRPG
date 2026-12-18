from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from app.schemas.mod import (
    DouluoRuleOverride,
    ModHemItem,
    ModManifest,
    ModNpcItem,
    ModPromptInjection,
    ModWorldbookEntry,
)

if TYPE_CHECKING:
    from app.schemas.character import CharacterCreatePayload


class ModStateError(ValueError):
    pass


@dataclass
class DivineContext:
    shield: bool = False
    notes: list[str] = field(default_factory=list)
    facts: dict[str, Any] = field(default_factory=dict)


class GameMod:
    """
    Base interface for all pluggable Douluo RPG MODs.

    To create a new MOD:
      1. Create a folder `backend/app/mods/<mod_id>/`
      2. Put a `mod.py` inside defining a subclass of `GameMod` and exporting `MOD = YourMod()`.
      3. Optionally add a matching frontend folder `frontend/src/mods/<mod_id>/index.tsx`
         exporting `default` (FrontendModDefinition) for custom UI panels.
      4. Both backend and frontend auto-discover MODs at startup — zero central boilerplate edits needed!
    """

    manifest: ModManifest

    def growth_bonuses(self, character: CharacterCreatePayload) -> dict[str, int]:
        """Flat attribute scores, before the global cap. No mutation or network I/O."""
        return {}

    starter_priority = 0
    pregame_guidance = ""
    pregame_example: dict[str, Any] | None = None

    def migrate_state(self, state: dict[str, Any], from_version: int) -> dict[str, Any]:
        """Upgrade an older payload to the current schema. Version 0 predates versioning."""
        return state

    def upgrade(self, state: dict[str, Any]) -> dict[str, Any]:
        raw = deepcopy(state)
        version = raw.pop("_schema_version", 0)
        target = self.manifest.state_version
        if type(version) is not int or not 0 <= version <= target:
            raise ModStateError(f"MOD「{self.manifest.name}」的存档格式不受支持，请检查插件版本。")
        if version < target:
            raw = self.migrate_state(raw, version)
        return {**raw, "_schema_version": target}

    def prepare_state(self, state: dict[str, Any], character: CharacterCreatePayload) -> dict[str, Any]:
        return self.current_state(self.normalize_state(self.upgrade(state), character))

    def current_state(self, state: dict[str, Any]) -> dict[str, Any]:
        """Hooks produce current data even when they rebuild state from scratch."""
        return {**state, "_schema_version": self.manifest.state_version}

    def initial_state(self, state: dict[str, Any], era: str, year: int) -> dict[str, Any]:
        return state or self.default_state()

    def pregame_override(self, state: dict[str, Any], era: str, year: int) -> dict[str, Any] | None:
        return None

    def pregame_summary(self, state: dict[str, Any], year: int) -> str:
        return ""

    def canon_aliases(self, era: str) -> dict[str, str]:
        return {}

    def divine_context(self, state: dict[str, Any]) -> DivineContext:
        return DivineContext()

    def starter_items(self, character: CharacterCreatePayload) -> bool:
        return False

    def starter_talent(self, character: CharacterCreatePayload) -> bool:
        return False

    def default_state(self) -> dict[str, Any]:
        return deepcopy(self.manifest.default_state)

    def normalize_state(
        self,
        state: dict[str, Any],
        character: CharacterCreatePayload,
    ) -> dict[str, Any]:
        """Clamp, derive computed fields, and backfill missing keys on MOD state."""
        merged = self.default_state()
        if isinstance(state, dict):
            merged.update(deepcopy(state))
        return merged

    def on_enable(
        self,
        character: CharacterCreatePayload,
        state: dict[str, Any],
        era: str,
    ) -> tuple[CharacterCreatePayload, dict[str, Any], list[str]]:
        """
        Called when this MOD is mounted onto a save (either during character creation or hot-plugged).
        May mutate character (e.g. assign signature martial souls) and return normalized state + notices.
        """
        norm = self.normalize_state(state, character)
        return character, norm, []

    def on_disable(
        self,
        character: CharacterCreatePayload,
        state: dict[str, Any],
    ) -> tuple[CharacterCreatePayload, list[str]]:
        """Called when this MOD is unmounted from a save."""
        return character, []

    def initial_worldbook_entries(self, era: str) -> list[ModWorldbookEntry]:
        """Save-scoped worldbook entries seeded idempotently when this MOD is enabled."""
        return []

    def initial_hems(self, era: str) -> list[ModHemItem]:
        """Permanent Historical Event Memories seeded when this MOD is enabled."""
        return []

    def initial_npcs(self, era: str) -> list[ModNpcItem]:
        """Initial NPCs seeded when this MOD is enabled."""
        return []

    def initial_npcs_for_state(self, era: str, state: dict[str, Any]) -> list[ModNpcItem]:
        """State-aware initial NPCs seeded when this MOD is enabled."""
        return self.initial_npcs(era)

    def on_save_db_seed(
        self,
        conn: Any,
        *,
        save_id: int,
        era: str,
        state: dict[str, Any],
    ) -> None:
        """Optional hook to transform save-scoped DB rows (e.g., world_events) when mounted."""
        return None

    def get_douluo_override(
        self,
        character: CharacterCreatePayload,
        state: dict[str, Any],
    ) -> DouluoRuleOverride | None:
        """
        Optional override for core Douluo progression rules (soul ring / soul bone blocking,
        custom bottleneck levels like 20/40/60/80/100, etc.).
        """
        return None

    def build_prompt_injection(
        self,
        character: CharacterCreatePayload,
        state: dict[str, Any],
        context: dict[str, Any],
    ) -> ModPromptInjection:
        """
        Inject MOD rules, world lore, live state snapshot, and <turn_check> verifications
        into the L1-L6 Narrator prompt pipeline.
        """
        return ModPromptInjection()

    def build_state_clerk_instruction(
        self,
        character: CharacterCreatePayload,
        state: dict[str, Any],
    ) -> tuple[str, dict[str, Any]]:
        """
        Return (instructions_text, patch_schema_example_dict) injected into State Clerk.
        State Clerk outputs delta patches under `mod_patches["<mod_id>"]`.
        """
        return "", {}

    def apply_state_patch(
        self,
        character: CharacterCreatePayload,
        state: dict[str, Any],
        mod_patch: dict[str, Any],
        turn_context: dict[str, Any],
    ) -> tuple[CharacterCreatePayload, dict[str, Any], list[str]]:
        """
        Validate and apply State Clerk's `mod_patches["<mod_id>"]` (and per-turn passive ticks).
        Called on EVERY turn settlement when this MOD is enabled, even if `mod_patch` is empty.
        """
        norm = self.normalize_state(state, character)
        return character, norm, []

    def on_world_tick(
        self,
        days: int,
        activity_desc: str,
        character: CharacterCreatePayload,
        state: dict[str, Any],
    ) -> tuple[CharacterCreatePayload, dict[str, Any], str]:
        """
        Deterministic progression during World Tick / time-skip / retreat.
        Returns (updated_character, updated_state, report_summary).
        """
        return character, self.normalize_state(state, character), ""

    def handle_action(
        self,
        action: str,
        payload: dict[str, Any],
        character: CharacterCreatePayload,
        state: dict[str, Any],
    ) -> tuple[CharacterCreatePayload, dict[str, Any], list[str]]:
        """
        Handle interactive UI actions triggered directly from this MOD's special UI panel
        via `POST /api/saves/{save_id}/mods/{mod_id}/action`.
        """
        raise ValueError(f"MOD '{self.manifest.id}' 不支持动作：{action}")

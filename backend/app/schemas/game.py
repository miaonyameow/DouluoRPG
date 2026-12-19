from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

from app.schemas.character import CharacterCreatePayload, CharacterResponse
from app.schemas.mod import ModHemItem, ModNpcItem, ModWorldbookEntry

EraType = Literal["douluo_1", "douluo_2", "douluo_3"]
DirectorIntensity = Literal["strong", "medium", "sandbox"]
MemoryType = Literal["STM", "LTM", "HEM"]
NarrativePov = Literal["first", "second", "third"]
WordCountPreset = Literal["compact", "standard", "rich", "epic", "custom"]
CotDepthPreset = Literal["compact", "deep", "ultra"]
CritiqueMode = Literal["rewrite_current", "next_turn"]


class RumorItem(BaseModel):
    id: str = ""
    category: Literal["headline", "rumor", "gossip"] = "rumor"
    title: str
    content: str
    location: str = ""
    date: str = ""
    source: str = "斗罗风闻报"
    is_new: bool = True
    received_date: str = ""


class QuestItem(BaseModel):
    id: str = ""
    title: str
    type: Literal["main", "side"] = "side"
    status: Literal["active", "completed", "failed"] = "active"
    progress: str = ""
    desc: str = ""


class NearbyLocationItem(BaseModel):
    name: str
    travel_mode: str = "步行"
    eta: str = "约半个时辰"
    desc: str = ""


class FactionDynamicItem(BaseModel):
    counterpart: str = ""
    stance: str = ""
    interest: str = ""
    faction: str
    summary: str
    date: str = ""
    known_by_player: bool = True


class DanmakuComment(BaseModel):
    user: str = "路人魂师"
    text: str
    color: str = "#e6e1d6"


class DanmakuBundle(BaseModel):
    room_title: str = "斗罗大陆实况直播间"
    highlight_tag: str = "剧情推进"
    comments: list[DanmakuComment] = Field(default_factory=list)


class SaveCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    era: EraType = "douluo_1"
    start_year: int | None = None
    current_date: str = "斗罗历2637年6月"
    time_of_day: str = "正午"
    season: str = "夏季"
    weather: str = "晴朗"
    current_location: str = "圣魂村"
    scene_summary: str = ""
    enable_danmaku: bool = True
    narrative_pov: NarrativePov = "second"
    writing_style: str = "douluo_canon"
    writing_style_custom: str = ""
    target_word_count: WordCountPreset = "standard"
    custom_word_min: int = Field(default=1200, ge=200, le=10000)
    custom_word_max: int = Field(default=2000, ge=300, le=12000)
    cot_depth: CotDepthPreset = "deep"
    divine_watch_enabled: bool = True
    pregame_backstory: str = ""
    opening_pitch: str = ""
    is_awakening_start: bool = False
    enabled_mods: list[str] = Field(default_factory=list)
    character: CharacterCreatePayload = Field(default_factory=CharacterCreatePayload)
    initial_worldbook_entries: list[ModWorldbookEntry] = Field(default_factory=list)
    initial_hems: list[ModHemItem] = Field(default_factory=list)
    initial_npcs: list[ModNpcItem] = Field(default_factory=list)
    pregame_event_updates: list[dict[str, Any]] = Field(default_factory=list)
    pregame_butterflies: list[dict[str, Any]] = Field(default_factory=list)
    pregame_npc_overrides: list[dict[str, Any]] = Field(default_factory=list)


class SaveResponse(BaseModel):
    required_mods: list[dict] = Field(default_factory=list)
    id: int
    name: str
    era: EraType
    current_date: str
    time_of_day: str = "正午"
    season: str = "春季"
    weather: str = "晴朗"
    current_location: str
    scene_summary: str
    quests: list[QuestItem] = Field(default_factory=list)
    nearby_locations: list[NearbyLocationItem] = Field(default_factory=list)
    faction_dynamics: list[FactionDynamicItem] = Field(default_factory=list)
    rumors: list[RumorItem] = Field(default_factory=list)
    director_intensity: DirectorIntensity
    fog_of_war: bool
    enable_danmaku: bool = True
    narrative_pov: NarrativePov = "second"
    writing_style: str = "douluo_canon"
    writing_style_custom: str = ""
    target_word_count: WordCountPreset = "standard"
    custom_word_min: int = 1200
    custom_word_max: int = 2000
    cot_depth: CotDepthPreset = "deep"
    pending_critique_directive: str = ""
    divine_watch_enabled: bool = True
    pregame_backstory: str = ""
    opening_pitch: str = ""
    enabled_mods: list[str] = Field(default_factory=list)
    active_preset_id: int | None = None
    current_turn: int
    updated_at: str


class SaveSettingsPatchRequest(BaseModel):
    enable_danmaku: bool | None = None
    fog_of_war: bool | None = None
    director_intensity: DirectorIntensity | None = None
    narrative_pov: NarrativePov | None = None
    writing_style: str | None = None
    writing_style_custom: str | None = None
    target_word_count: WordCountPreset | None = None
    custom_word_min: int | None = Field(default=None, ge=200, le=10000)
    custom_word_max: int | None = Field(default=None, ge=300, le=12000)
    cot_depth: CotDepthPreset | None = None
    divine_watch_enabled: bool | None = None


class NpcResponse(BaseModel):
    id: int
    save_id: int
    name: str
    identity: str
    power_desc: str
    affinity: int
    relationship: str
    life_status: str
    known_by_player: bool
    personality_anchor: str = ""
    affinity_monologue: str = ""
    relations: list[dict[str, Any]] = Field(default_factory=list)
    appearance_state: str = ""
    notes: str = ""
    is_favorite: bool = False
    favorite_locked: bool = False
    current_location: str = ""
    current_activity: str = ""
    activity_updated_at: str = ""


class NpcFavoritePatchRequest(BaseModel):
    is_favorite: bool


class SaveFullStateResponse(BaseModel):
    save: SaveResponse
    character: CharacterResponse
    npcs: list[NpcResponse] = Field(default_factory=list)


class GMEditState(BaseModel):
    save: SaveResponse
    character: CharacterResponse
    revision: int


class MessageResponse(BaseModel):
    favorite_text: str = ""
    journal: list[str] = Field(default_factory=list)
    id: int
    save_id: int
    turn_index: int
    role: Literal["user", "assistant"]
    content: str
    choices: list[str] = Field(default_factory=list)
    state_status: Literal["pending", "done", "failed"] = "done"
    has_snapshot: bool = True
    can_rewrite: bool = False
    cot_log: str = ""
    cot_length: int = 0
    danmaku: DanmakuBundle | None = None
    created_at: str


class MessagePage(BaseModel):
    messages: list[MessageResponse]
    has_more: bool


class MessageUpdateRequest(BaseModel):
    content: str = Field(..., min_length=1)
    cot_log: str | None = None


class TurnStreamRequest(BaseModel):
    content: str = Field(..., min_length=1)
    ooc_directive: str = ""


class OpeningStreamRequest(BaseModel):
    opening_pitch: str = ""
    ooc_directive: str = ""


class TurnSettleRequest(BaseModel):
    message_id: int | None = None


class TurnSettleResponse(BaseModel):
    journal: list[str] = Field(default_factory=list)
    message_id: int
    state_status: Literal["done", "failed"]
    choices: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    stm_compacted: bool = False
    error: str | None = None
    save: SaveResponse
    character: CharacterResponse
    npcs: list[NpcResponse] = Field(default_factory=list)


class TurnDanmakuRequest(BaseModel):
    message_id: int | None = None


class TurnDanmakuResponse(BaseModel):
    message_id: int
    danmaku: DanmakuBundle


class RollbackRequest(BaseModel):
    target_turn: int = Field(..., ge=0)
    mode: Literal["to_turn_end", "before_turn"] = "to_turn_end"


class RollbackResponse(BaseModel):
    restored_turn: int
    deleted_messages: int
    deleted_memories: int
    regenerated_user_text: str | None = None
    save: SaveResponse
    character: CharacterResponse
    npcs: list[NpcResponse] = Field(default_factory=list)
    messages: list[MessageResponse] = Field(default_factory=list)


class EventInfo(BaseModel):
    title: str = Field("", max_length=80)
    people: list[str] = Field(default_factory=list, max_length=24)
    known_by: list[str] = Field(default_factory=list, max_length=24)
    important: bool = False
    pending: bool = False
    consequence: str = Field("", max_length=300)
    # Existing HEMs remain authoritative unless the user explicitly opts out.
    always: bool = True
    from_turn: bool = False
    resolved: bool = False


class MemorySource(BaseModel):
    start_turn: int
    end_turn: int
    event_date: str
    location: str
    summary_text: str


class MemoryItemResponse(BaseModel):
    event: EventInfo = Field(default_factory=EventInfo)
    has_sources: bool = False
    id: int
    save_id: int
    start_turn: int
    end_turn: int
    memory_type: MemoryType
    event_date: str = ""
    location: str = ""
    summary_text: str
    updated_at: str


class MemoryCreateRequest(BaseModel):
    event: EventInfo = Field(default_factory=EventInfo)
    memory_type: MemoryType = "HEM"
    start_turn: int = 0
    end_turn: int = 0
    event_date: str = ""
    location: str = ""
    summary_text: str = Field(..., min_length=1)


class MemoryUpdateRequest(BaseModel):
    event: EventInfo | None = None
    memory_type: MemoryType | None = None
    event_date: str | None = None
    location: str | None = None
    summary_text: str | None = Field(default=None, min_length=1)


class MemoryCompactResponse(BaseModel):
    compacted: bool
    compacted_stm_count: int = 0
    created_ltm: MemoryItemResponse | None = None
    remaining_stm_count: int = 0
    detail: str = ""


class ParseLoreRequest(BaseModel):
    long_lore: str = Field(..., min_length=5)
    era: EraType = "douluo_1"


class ParseLoreResponse(BaseModel):
    character: CharacterCreatePayload
    suggested_save_name: str = ""
    suggested_location: str = ""


class ExpandCharacterRequest(BaseModel):
    era: EraType = "douluo_1"
    start_year: int | None = None
    start_date: str = ""
    start_location: str = ""
    pregame_backstory: str = ""
    pregame_butterflies: list[str] = Field(default_factory=list)
    is_awakening_start: bool = False
    enabled_mods: list[str] = Field(default_factory=list)
    character: CharacterCreatePayload


class ExpandCharacterResponse(BaseModel):
    character: CharacterCreatePayload
    summary_card: str
    opening_pitch: str = ""
    used_fallback: bool = False
    notes: str = ""


class RegenerateOpeningPitchRequest(BaseModel):
    era: EraType = "douluo_1"
    start_year: int | None = None
    start_date: str = ""
    start_location: str = ""
    pregame_backstory: str = ""
    pregame_butterflies: list[str] = Field(default_factory=list)
    is_awakening_start: bool = False
    enabled_mods: list[str] = Field(default_factory=list)
    character: CharacterCreatePayload
    previous_pitch: str = ""


class RegenerateOpeningPitchResponse(BaseModel):
    opening_pitch: str
    used_fallback: bool = False


class WritingStylePresetItem(BaseModel):
    id: str
    name: str
    short_label: str
    tagline: str
    prompt_text: str


class WorldPulseResponse(BaseModel):
    updated_npcs: list[NpcResponse] = Field(default_factory=list)
    rumors: list[RumorItem] = Field(default_factory=list)
    new_rumors_count: int = 0
    used_fallback: bool = False
    summary: str = ""


# ==================== V0.0.4 Critique / Correction Loop ====================

class CritiqueMemoryPatch(BaseModel):
    action: Literal["update", "create", "delete"] = "create"
    memory_id: int | None = None
    memory_type: MemoryType = "HEM"
    event_date: str = ""
    location: str = ""
    summary_text: str = ""
    reason: str = ""


class CritiqueWorldbookPatch(BaseModel):
    action: Literal["update", "create"] = "create"
    entry_id: int | None = None
    layer: Literal["universe", "era", "dynamic"] = "dynamic"
    era_visibility: Literal["public", "hidden_in_d1_d2", "secret_truth"] = "public"
    title: str = ""
    keywords: list[str] = Field(default_factory=list)
    content: str = ""
    priority: int = 150
    reason: str = ""


class CritiqueCharacterPatch(BaseModel):
    summary_note: str = ""
    status_tags_add: list[str] = Field(default_factory=list)
    status_tags_remove: list[str] = Field(default_factory=list)
    long_lore_append: str = ""


class CritiqueNpcPatch(BaseModel):
    name: str
    identity: str | None = None
    power_desc: str | None = None
    relationship: str | None = None
    life_status: Literal["alive", "injured", "missing", "dead"] | None = None
    notes_append: str = ""
    reason: str = ""


class CritiqueAnalyzeRequest(BaseModel):
    message_id: int | None = None
    feedback: str = Field(..., min_length=2)
    mode: CritiqueMode = "rewrite_current"


class CritiqueAnalyzeResponse(BaseModel):
    message_id: int
    turn_index: int
    mode: CritiqueMode
    diagnosis: str = ""
    rewrite_directive: str = ""
    memory_patches: list[CritiqueMemoryPatch] = Field(default_factory=list)
    worldbook_patches: list[CritiqueWorldbookPatch] = Field(default_factory=list)
    character_patch: CritiqueCharacterPatch | None = None
    npc_patches: list[CritiqueNpcPatch] = Field(default_factory=list)
    used_fallback: bool = False


class CritiqueApplyRequest(BaseModel):
    fate_reroll: bool = False
    message_id: int
    mode: CritiqueMode = "rewrite_current"
    rewrite_directive: str = ""
    memory_patches: list[CritiqueMemoryPatch] = Field(default_factory=list)
    worldbook_patches: list[CritiqueWorldbookPatch] = Field(default_factory=list)
    character_patch: CritiqueCharacterPatch | None = None
    npc_patches: list[CritiqueNpcPatch] = Field(default_factory=list)


class CritiqueApplyResponse(BaseModel):
    applied_summary: list[str] = Field(default_factory=list)
    mode: CritiqueMode
    needs_rewrite: bool = False
    is_opening_rewrite: bool = False
    rewrite_user_text: str | None = None
    rewrite_ooc_directive: str = ""
    save: SaveResponse
    character: CharacterResponse
    npcs: list[NpcResponse] = Field(default_factory=list)
    messages: list[MessageResponse] = Field(default_factory=list)


# ==================== V0.0.4 Pregame Backstory Butterfly Deduction ====================

class PregameEventUpdate(BaseModel):
    event_key: str
    title: str
    status: Literal["canon", "diverged", "cancelled"] = "diverged"
    actual_outcome: str


class PregameButterflyDraft(BaseModel):
    cause: str
    world_truth: str
    rumor_text: str = ""
    known_by_player: bool = True


class PregameNpcOverride(BaseModel):
    name: str
    identity: str = ""
    power_desc: str = ""
    life_status: Literal["alive", "injured", "missing", "dead"] = "alive"
    relationship: str = "未识"
    affinity: int = 0
    current_location: str = ""
    notes: str = ""
    known_by_player: bool = False


class DeducePregameButterfliesRequest(BaseModel):
    era: EraType = "douluo_1"
    start_year: int | None = None
    start_date: str = ""
    start_location: str = ""
    pregame_backstory: str = ""
    character: CharacterCreatePayload
    enabled_mods: list[str] = Field(default_factory=list)


class DeducePregameButterfliesResponse(BaseModel):
    has_butterflies: bool = False
    summary: str = ""
    event_updates: list[PregameEventUpdate] = Field(default_factory=list)
    butterflies: list[PregameButterflyDraft] = Field(default_factory=list)
    npc_overrides: list[PregameNpcOverride] = Field(default_factory=list)
    mod_state_overrides: dict[str, dict[str, Any]] = Field(default_factory=dict)
    used_fallback: bool = False


class CharacterCreatorPresetSaveRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    era: EraType = "douluo_1"
    summary: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)


class CharacterCreatorPresetItem(BaseModel):
    id: int
    name: str
    era: EraType = "douluo_1"
    summary: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str

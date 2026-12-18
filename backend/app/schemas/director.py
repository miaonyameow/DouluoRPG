from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

from app.schemas.game import DirectorIntensity, FactionDynamicItem

WorldEventStatus = Literal["pending", "canon", "diverged", "cancelled"]
WorldEventTier = Literal["major", "minor"]
ArcBeatStatus = Literal["todo", "active", "done", "revised"]


class WorldEventItem(BaseModel):
    id: int
    save_id: int
    era: str
    event_key: str = ""
    event_tier: WorldEventTier = "major"
    event_year: int | None = None
    event_month: int | None = None
    parent_event_key: str = ""
    location: str = ""
    chapter_start_seq: int | None = None
    chapter_end_seq: int | None = None
    title: str
    scheduled_time: str
    key_actors: list[str] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)
    canon_outcome: str
    status: WorldEventStatus = "pending"
    actual_outcome: str = ""
    dependencies: list[str] = Field(default_factory=list)
    dependency_state: Literal["ready", "waiting", "disrupted", "resolved"] = "ready"
    dependency_reason: str = ""


class ButterflyLogItem(BaseModel):
    rumor_in_transit: bool = False
    id: int
    save_id: int
    trigger_turn: int
    cause: str
    world_truth: str
    rumor_text: str = ""
    known_by_player: bool = False
    created_at: str = ""


class UpcomingForecastItem(BaseModel):
    id: int
    save_id: int
    expected_date: str
    location: str
    title: str
    spoiler_detail: str
    revealed: bool = False
    created_at: str = ""


class ArcBeatItem(BaseModel):
    beat: str
    status: ArcBeatStatus = "todo"


class DirectorOutlineItem(BaseModel):
    save_id: int
    player_goal: str = ""
    current_arc_title: str = ""
    arc_beats: list[ArcBeatItem] = Field(default_factory=list)
    long_term_threads: list[str] = Field(default_factory=list)
    last_director_cue: str = ""
    stagnation_counter: int = 0
    updated_at: str = ""


class DivineWatchLogItem(BaseModel):
    id: str
    date: str = ""
    turn: int = 0
    turn_range: str = ""
    is_consolidated: bool = False
    deviation_delta: int = 0
    tier_label: str = "静观其变"
    tang_san_thought: str = ""
    intervention_action: str = ""
    player_omen: str = ""
    revealed: bool = False


class DivineWatchState(BaseModel):
    enabled: bool = False
    deviation_score: int = 5
    tier: int = 0
    tier_label: str = "静观其变"
    active_agents: list[str] = Field(default_factory=list)
    last_check_date: str = ""
    last_check_turn: int = 0
    narrator_directive: str = ""
    shielded_by_truesight: bool = False
    logs: list[DivineWatchLogItem] = Field(default_factory=list)


class DirectorStateResponse(BaseModel):
    save_id: int
    era: str
    current_date: str
    director_intensity: DirectorIntensity
    fog_of_war: bool
    outline: DirectorOutlineItem
    world_events: list[WorldEventItem] = Field(default_factory=list)
    butterfly_logs: list[ButterflyLogItem] = Field(default_factory=list)
    upcoming_forecasts: list[UpcomingForecastItem] = Field(default_factory=list)
    faction_dynamics: list[FactionDynamicItem] = Field(default_factory=list)
    divine_watch: DivineWatchState | None = None


class DirectorUpdateRequest(BaseModel):
    player_goal: str | None = None
    current_arc_title: str | None = None
    arc_beats: list[ArcBeatItem] | None = None
    long_term_threads: list[str] | None = None
    last_director_cue: str | None = None
    director_intensity: DirectorIntensity | None = None
    fog_of_war: bool | None = None
    divine_watch_enabled: bool | None = None
    regenerate_outline: bool = False


class WorldTickRequest(BaseModel):
    focus_event_id: int | None = Field(default=None, ge=1)
    advance_days: int = Field(default=7, ge=0, le=365)
    activity_desc: str = Field(default="闭关修炼与休整", max_length=300)
    major_event_note: str = Field(default="", max_length=500)
    trigger_reason: Literal["player_manual", "time_elapsed", "major_intervention"] = "player_manual"


class NpcMovementSummary(BaseModel):
    name: str
    life_status: str | None = None
    note: str


class WorldTickResponse(BaseModel):
    new_date: str
    summary: str
    used_fallback: bool = False
    cultivation_report: str = ""
    updated_events: list[WorldEventItem] = Field(default_factory=list)
    new_butterflies: list[ButterflyLogItem] = Field(default_factory=list)
    new_forecasts: list[UpcomingForecastItem] = Field(default_factory=list)
    npc_movement_count: int = 0
    npc_movements: list[NpcMovementSummary] = Field(default_factory=list)
    faction_dynamics: list[FactionDynamicItem] = Field(default_factory=list)
    director_cue: str = ""
    state: DirectorStateResponse

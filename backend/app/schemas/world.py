from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field

WorldbookLayer = Literal["universe", "era", "dynamic"]
WorldbookEraScope = Literal["all", "douluo_1", "douluo_2", "douluo_3", "douluo_4", "god_realm"]
WorldbookVisibility = Literal["public", "hidden_in_d1_d2", "secret_truth"]


class WorldbookEntryCreate(BaseModel):
    save_id: int | None = None
    layer: WorldbookLayer = "dynamic"
    era_scope: WorldbookEraScope = "all"
    era_visibility: WorldbookVisibility = "public"
    title: str = Field(..., min_length=1, max_length=120)
    keywords: list[str] = Field(default_factory=list)
    content: str = Field(..., min_length=1)
    enabled: bool = True
    priority: int = Field(default=100, ge=0, le=9999)


class WorldbookEntryUpdate(BaseModel):
    layer: WorldbookLayer | None = None
    era_scope: WorldbookEraScope | None = None
    era_visibility: WorldbookVisibility | None = None
    title: str | None = Field(default=None, min_length=1, max_length=120)
    keywords: list[str] | None = None
    content: str | None = Field(default=None, min_length=1)
    enabled: bool | None = None
    priority: int | None = Field(default=None, ge=0, le=9999)


class WorldbookEntryResponse(BaseModel):
    id: int
    save_id: int | None = None
    layer: WorldbookLayer
    era_scope: str
    era_visibility: WorldbookVisibility
    title: str
    keywords: list[str] = Field(default_factory=list)
    content: str
    enabled: bool
    priority: int


class WorldbookBulkImportRequest(BaseModel):
    save_id: int | None = None
    replace_existing: bool = False
    entries: list[WorldbookEntryCreate]


class WorldbookBulkImportResponse(BaseModel):
    imported: int
    updated: int
    total: int


class TriggeredWorldbookMeta(BaseModel):
    id: int
    layer: str
    title: str
    era_visibility: str
    matched_keywords: list[str] = Field(default_factory=list)
    estimated_tokens: int


class PromptLayerItem(BaseModel):
    layer: str
    title: str
    content: str
    estimated_tokens: int
    meta: dict[str, Any] = Field(default_factory=dict)


class RecalledMemory(BaseModel):
    memory_id: int
    memory_type: str
    start_turn: int
    end_turn: int
    from_archive: bool
    reasons: list[str]
    text: str
    estimated_tokens: int


class PromptPreviewResponse(BaseModel):
    save_id: int
    era: str
    active_preset_name: str | None = None
    sampling_params: dict[str, Any] = Field(default_factory=dict)
    context_window: int
    reserved_output: int
    input_budget: int
    memory_budget: int
    recalled: list[RecalledMemory]
    omitted_npcs: int
    budget_error: str = ""
    total_estimated_tokens: int
    layers: list[PromptLayerItem]
    triggered_worldbook: list[TriggeredWorldbookMeta]
    hem_count: int
    ltm_count: int
    stm_count: int
    history_turns_included: int
    messages: list[dict[str, str]]

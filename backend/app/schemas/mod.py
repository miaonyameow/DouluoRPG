from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


ModCategory = Literal["power_system", "character_rewrite", "world_rule", "ui_utility"]

MOD_CATEGORY_LABELS: dict[str, str] = {
    "power_system": "力量体系",
    "character_rewrite": "人物改写",
    "world_rule": "世界规则",
    "ui_utility": "辅助体验",
}


class ModWorldbookEntry(BaseModel):
    layer: Literal["universe", "era", "dynamic"] = "universe"
    era_visibility: Literal["public", "hidden_in_d1_d2", "secret_truth"] = "public"
    title: str
    keywords: list[str] = Field(default_factory=list)
    content: str
    priority: int = 120


class ModHemItem(BaseModel):
    event_date: str = ""
    location: str = ""
    summary_text: str


class ModNpcItem(BaseModel):
    name: str
    identity: str = ""
    power_desc: str = ""
    affinity: int = Field(default=0, ge=-100, le=100)
    relationship: str = "初识"
    life_status: Literal["alive", "injured", "missing", "dead"] = "alive"
    known_by_player: bool = True
    personality_anchor: str = ""
    affinity_monologue: str = ""
    appearance_state: str = ""
    notes: str = ""


class DouluoBindingConfig(BaseModel):
    """Built-in Douluo system binding rules declared by a MOD (replaces manual player checkbox)."""
    enable_douluo: bool = True
    locks_martial_souls: bool = False
    hide_martial_soul_picker: bool = False
    allow_no_martial_soul: bool = False
    default_soul_power: int | None = None
    default_innate_soul_power: int | None = None


class ModManifest(BaseModel):
    options: dict[str,Any] = Field(default_factory=dict)
    revision: str = ""
    ui: bool = False
    css: bool = False
    kind: str = "content"
    requires: dict[str, str] = Field(default_factory=dict)
    id: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=100)
    short_name: str = Field(default="", max_length=24)
    version: str = "1.0.0"
    state_version: int = Field(default=1, ge=1)
    capabilities: list[str] = Field(default_factory=list)
    author: str = "未署名"
    category: str = "power_system"
    category_label: str = "力量体系"
    era_scope: list[str] = Field(default_factory=list)
    icon: str = "spark"
    accent_color: str = "#d99b38"
    description: str = ""
    features: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    conflicts_with: list[str] = Field(default_factory=list)
    soft_conflicts_with: list[str] = Field(default_factory=list)
    conflict_notes: dict[str, str] = Field(default_factory=dict)
    douluo_binding: DouluoBindingConfig = Field(default_factory=DouluoBindingConfig)
    recommended_pov: Literal["first", "second", "third"] | None = None
    recommended_writing_style: str | None = None
    has_special_ui: bool = True
    special_ui_title: str = ""
    default_state: dict[str, Any] = Field(default_factory=dict)


class ModPromptInjection(BaseModel):
    l1_rules: list[str] = Field(default_factory=list)
    l3_lore: list[str] = Field(default_factory=list)
    l4_status: list[str] = Field(default_factory=list)
    turn_check_items: list[str] = Field(default_factory=list)


class DouluoRuleOverride(BaseModel):
    block_soul_rings: bool = False
    block_soul_rings_reason: str = ""
    block_soul_bones: bool = False
    block_soul_bones_reason: str = ""
    custom_bottleneck_levels: list[int] | None = None
    unlocked_bottleneck_count: int | None = None
    bottleneck_label: str = "魂环瓶颈"
    bottleneck_hint: str = "需先吸收对应魂环"


class ModToggleRequest(BaseModel):
    mod_id: str = Field(..., min_length=1, max_length=64)
    initial_state: dict[str, Any] | None = None
    apply_recommended_settings: bool = False


class ModStateUpdateRequest(BaseModel):
    state: dict[str, Any]


class ModActionRequest(BaseModel):
    action: str = Field(..., min_length=1, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)

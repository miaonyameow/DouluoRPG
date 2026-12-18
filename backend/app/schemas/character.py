from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


# ---------- Standard Douluo Track ----------

RingColor = Literal["white", "yellow", "purple", "black", "red", "gold"]
RingColorOrAuto = Literal["auto", "white", "yellow", "purple", "black", "red", "gold"]
QualityGrade = Literal["D", "C", "B", "A", "S", "SS"]
SpecialTalentCategory = Literal["体质/机缘", "领域", "秘法/自创技", "魂骨/血脉"]
SoulBoneSlot = Literal["head", "torso", "left_arm", "right_arm", "left_leg", "right_leg", "external"]

QUALITY_GRADE_LABELS: dict[str, str] = {
    "D": "废武魂",
    "C": "普通武魂",
    "B": "高级武魂",
    "A": "顶级武魂",
    "S": "超级武魂",
    "SS": "神级武魂",
}


def _normalize_quality_grade(v: Any) -> str:
    s = str(v or "B").strip().upper()
    if s in QUALITY_GRADE_LABELS:
        return s
    label_to_grade = {
        "废": "D",
        "普通": "C",
        "高级": "B",
        "顶级": "A",
        "超级": "S",
        "神": "SS",
    }
    for k, g in label_to_grade.items():
        if k in s:
            return g
    return "B"


def _normalize_talent_category(v: Any) -> str:
    s = str(v or "").strip()
    if s in ("体质/机缘", "领域", "秘法/自创技", "魂骨/血脉"):
        return s
    if any(k in s for k in ("领域", "domain", "结界")):
        return "领域"
    if any(k in s for k in ("魂骨", "血脉", "外附", "龙王", "传承")):
        return "魂骨/血脉"
    if any(k in s for k in ("秘法", "自创", "功法", "绝学", "锤法", "步法", "瞳", "锻造", "铭文")):
        return "秘法/自创技"
    return "体质/机缘"


def _normalize_ring_color(v: Any) -> str:
    s = str(v or "").strip().lower()
    if s in ("", "auto", "none", "null", "未定", "自动", "由ai决定"):
        return "auto"
    if s in ("white", "yellow", "purple", "black", "red", "gold"):
        return s
    if "百万" in s or "金" in s or "gold" in s:
        return "gold"
    if "十万" in s or "红" in s or "red" in s:
        return "red"
    if "万" in s or "黑" in s or "black" in s:
        return "black"
    if "千" in s or "紫" in s or "purple" in s:
        return "purple"
    if "百" in s or "黄" in s or "yellow" in s:
        return "yellow"
    if "十" in s or "白" in s or "white" in s:
        return "white"
    return "auto"


class SoulRing(BaseModel):
    index: int = Field(default=1, ge=1)
    age: int = Field(default=0, ge=0)
    color: RingColorOrAuto = "auto"
    source: str = ""
    skill_name: str = ""
    skill_desc: str = ""

    @field_validator("color", mode="before")
    @classmethod
    def coerce_ring_color(cls, v: Any) -> str:
        return _normalize_ring_color(v)


class MartialSoul(BaseModel):
    name: str
    type: str = ""
    quality_grade: QualityGrade = "B"
    quality_label: str = "高级武魂"
    attributes: list[str] = Field(default_factory=list)
    traits: str = ""
    description: str = ""
    ringless: bool = False
    rings: list[SoulRing] = Field(default_factory=list)
    innate_skills: list[str] = Field(default_factory=list)

    @field_validator("quality_grade", mode="before")
    @classmethod
    def coerce_quality_grade(cls, v: Any) -> str:
        return _normalize_quality_grade(v)

    @field_validator("attributes", mode="before")
    @classmethod
    def coerce_attributes(cls, v: Any) -> list[str]:
        if v is None:
            return []
        if isinstance(v, str):
            return [x.strip() for x in v.replace("、", ",").replace("，", ",").split(",") if x.strip()]
        if isinstance(v, list):
            return [str(x).strip() for x in v if str(x).strip()]
        return []


class SpecialTalentItem(BaseModel):
    name: str
    category: SpecialTalentCategory = "体质/机缘"
    grade: str = ""
    source: str = ""
    desc: str = ""

    @field_validator("category", mode="before")
    @classmethod
    def coerce_category(cls, v: Any) -> str:
        return _normalize_talent_category(v)


def _normalize_soul_bone_slot(v: Any) -> str:
    s = str(v or "external").strip().lower()
    if s in ("head", "torso", "left_arm", "right_arm", "left_leg", "right_leg", "external"):
        return s
    if any(k in s for k in ("头", "颅", "脑", "head")):
        return "head"
    if any(k in s for k in ("躯", "胸", "脊", "torso", "body")):
        return "torso"
    if "左" in s and any(k in s for k in ("臂", "手", "腕", "arm")):
        return "left_arm"
    if "右" in s and any(k in s for k in ("臂", "手", "腕", "arm")):
        return "right_arm"
    if "左" in s and any(k in s for k in ("腿", "脚", "足", "leg")):
        return "left_leg"
    if "右" in s and any(k in s for k in ("腿", "脚", "足", "leg")):
        return "right_leg"
    return "external"


class PixelAppearance(BaseModel):
    """Extra pixel layers. Keep style IDs append-only for presets and snapshots."""
    enabled: bool = True
    face: int = Field(ge=0, le=7)
    mantle: int = Field(ge=0, le=7)
    bg: int = Field(ge=0, le=4)
    boot: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    charm: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    metal: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    cape: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")


class AvatarConfig(BaseModel):
    model_config = {"extra": "allow"}
    pixel: PixelAppearance | None = None
    body_type: Literal["masculine", "feminine", "neutral"] = "masculine"
    skin_tone: str = "#f3cfa6"
    hair_style: str = "spiky"
    hair_color: str = "#222533"
    eye_color: str = "#2f78c4"
    outfit_style: str = "adventurer"
    outfit_primary: str = "#386fa4"
    outfit_secondary: str = "#d99b38"
    accessory: str = "none"


class SoulBoneItem(BaseModel):
    slot: SoulBoneSlot = "external"
    name: str
    age: int = Field(default=10000, ge=100)
    source: str = ""
    skill_name: str = ""
    skill_desc: str = ""

    @field_validator("slot", mode="before")
    @classmethod
    def coerce_slot(cls, v: Any) -> str:
        return _normalize_soul_bone_slot(v)


class CharacterProfile(BaseModel):
    age: int | None = None
    birth_year: int | None = None
    gender: str = ""
    sexual_orientation: str = ""
    personality: str = ""
    appearance: str = ""
    background: str = ""
    combat_style: str = ""
    summary_card: str = ""


class Growth(BaseModel):
    difficulty: Literal["剧情","标准","硬核"] = "标准"
    fate: int = Field(default=1,ge=0,le=5)
    dry: int = Field(default=0,ge=0,le=19)
    mutations: list[str] = Field(default_factory=list)
    duel: dict[str, Any] = Field(default_factory=dict)
    victories: int = Field(default=0,ge=0)
    mastery: dict[str,int] = Field(default_factory=dict)
    research: dict[str,int] = Field(default_factory=dict)
    designs: dict[str,str] = Field(default_factory=dict)
    hunt: dict[str, Any] = Field(default_factory=dict)
    fatigue: int = Field(default=0, ge=0, le=100)
    training: dict[str, int] = Field(default_factory=dict)


class DouluoState(BaseModel):
    growth: Growth = Field(default_factory=Growth)
    soul_power: int = Field(default=1, ge=0, le=100)
    is_bottleneck: bool = False
    rank_title: str = "魂士"
    innate_soul_power: int = Field(default=1, ge=0, le=20)
    current_mp: int | None = None
    max_mp: int | None = None
    cultivation_progress: int = Field(default=0, ge=0, le=100)
    overflow_progress: int = Field(default=0, ge=0, le=200)
    martial_souls: list[MartialSoul] = Field(default_factory=list)


# ---------- Pluggable MOD States ----------
# Each enabled MOD stores its own normalized state dict under `character.mod_states[mod_id]`.


# ---------- Categorized Inventory ----------

class SoulToolItem(BaseModel):
    name: str
    tier: str = ""
    effect: str = ""
    cost: str = ""


class EquipmentItem(BaseModel):
    name: str
    grade: str = ""
    effect: str = ""


class ConsumableItem(BaseModel):
    name: str
    quantity: int = Field(default=1, ge=0)
    desc: str = ""


class TokenItem(BaseModel):
    name: str
    origin: str = ""
    desc: str = ""


class CategorizedInventory(BaseModel):
    soul_tools: list[SoulToolItem] = Field(default_factory=list)
    equipment: list[EquipmentItem] = Field(default_factory=list)
    consumables: list[ConsumableItem] = Field(default_factory=list)
    tokens: list[TokenItem] = Field(default_factory=list)


# ---------- Character API Models ----------

class CharacterCreatePayload(BaseModel):
    name: str = Field(default="无名旅者", min_length=1, max_length=80)
    title: str = ""
    long_lore: str = ""
    profile: CharacterProfile = Field(default_factory=CharacterProfile)
    avatar_config: AvatarConfig = Field(default_factory=AvatarConfig)
    soul_bones: list[SoulBoneItem] = Field(default_factory=list)
    special_talents: list[SpecialTalentItem] = Field(default_factory=list)
    status_tags: list[str] = Field(default_factory=list)
    enable_douluo: bool = True
    douluo_state: DouluoState = Field(default_factory=DouluoState)
    mod_states: dict[str, dict[str, Any]] = Field(default_factory=dict)
    gold_coins: int = Field(default=0, ge=0)
    categorized_inventory: CategorizedInventory = Field(default_factory=CategorizedInventory)


class CharacterResponse(CharacterCreatePayload):
    id: int
    save_id: int


# ---------- State Clerk Delta Patch Models ----------

class AddRingPatch(BaseModel):
    martial_soul_name: str = ""
    age: int = Field(..., ge=1)
    source: str = ""
    skill_name: str = ""
    skill_desc: str = ""


class ConsumablePatchItem(BaseModel):
    name: str
    quantity: int | None = None
    quantity_delta: int | None = None
    desc: str = ""


class InventoryPatch(BaseModel):
    add_soul_tools: list[SoulToolItem] = Field(default_factory=list)
    remove_soul_tools: list[str] = Field(default_factory=list)
    add_equipment: list[EquipmentItem] = Field(default_factory=list)
    remove_equipment: list[str] = Field(default_factory=list)
    update_consumables: list[ConsumablePatchItem] = Field(default_factory=list)
    remove_consumables: list[str] = Field(default_factory=list)
    add_tokens: list[TokenItem] = Field(default_factory=list)
    remove_tokens: list[str] = Field(default_factory=list)


def _normalize_life_status(v: Any) -> str | None:
    if v is None:
        return None
    s = str(v).strip().lower()
    if not s:
        return None
    if s in ("alive", "injured", "missing", "dead"):
        return s
    if any(k in s for k in ("死", "亡", "故", "陨", "dead", "kill", "deceased")):
        return "dead"
    if any(k in s for k in ("失踪", "下落不明", "未知", "消失", "missing", "lost")):
        return "missing"
    if any(k in s for k in ("伤", "晕", "昏", "毒", "濒", "虚弱", "injured", "wound", "hurt")):
        return "injured"
    return "alive"


class NpcPatch(BaseModel):
    name: str
    identity: str | None = None
    power_desc: str | None = None
    affinity_delta: int = 0
    relationship: str | None = None
    life_status: Literal["alive", "injured", "missing", "dead"] | None = None
    personality_anchor: str | None = None
    affinity_monologue: str | None = None
    appearance_state: str | None = None
    current_location: str | None = None
    current_activity: str | None = None
    notes: str | None = None

    @field_validator("life_status", mode="before")
    @classmethod
    def coerce_life_status(cls, v: Any) -> str | None:
        return _normalize_life_status(v)

    @field_validator("affinity_delta", mode="before")
    @classmethod
    def coerce_affinity_delta(cls, v: Any) -> int:
        if v is None or v == "":
            return 0
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return 0


class QuestPatchItem(BaseModel):
    id: str = ""
    title: str
    type: Literal["main", "side"] = "side"
    status: Literal["active", "completed", "failed"] = "active"
    progress: str = ""
    desc: str = ""

    @field_validator("type", mode="before")
    @classmethod
    def coerce_quest_type(cls, v: Any) -> str:
        s = str(v or "side").strip().lower()
        if s in ("main", "主线") or "主" in s:
            return "main"
        return "side"

    @field_validator("status", mode="before")
    @classmethod
    def coerce_quest_status(cls, v: Any) -> str:
        s = str(v or "active").strip().lower()
        if s in ("completed", "done") or any(k in s for k in ("完", "成", "结")):
            return "completed"
        if s in ("failed", "fail") or any(k in s for k in ("败", "弃", "消")):
            return "failed"
        return "active"


class NearbyLocationPatchItem(BaseModel):
    name: str
    travel_mode: str = "步行"
    eta: str = "约半个时辰"
    desc: str = ""


class StateClerkOutput(BaseModel):
    checks: Any = None
    # Douluo delta
    soul_power_delta: int = 0
    mp_delta: int = 0
    mp_set: int | None = None
    cultivation_progress_delta: int = 0
    add_rings: list[AddRingPatch] = Field(default_factory=list)
    add_soul_bones: list[SoulBoneItem] = Field(default_factory=list)
    remove_soul_bones: list[str] = Field(default_factory=list)
    add_special_talents: list[SpecialTalentItem] = Field(default_factory=list)
    remove_special_talents: list[str] = Field(default_factory=list)
    # Pluggable MOD patches (keyed by mod_id)
    mod_patches: dict[str, dict[str, Any]] = Field(default_factory=dict)
    # Shared character delta
    status_tags_add: list[str] = Field(default_factory=list)
    status_tags_remove: list[str] = Field(default_factory=list)
    gold_delta: int = 0
    inventory_patch: InventoryPatch = Field(default_factory=InventoryPatch)
    # Scene & world delta
    current_date: str | None = None
    time_of_day: str | None = None
    season: str | None = None
    weather: str | None = None
    current_location: str | None = None
    scene_summary: str | None = None
    quests_upsert: list[QuestPatchItem] = Field(default_factory=list)
    quests_remove: list[str] = Field(default_factory=list)
    nearby_locations: list[NearbyLocationPatchItem] | None = None
    npc_insights: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("npc_insights", mode="before")
    @classmethod
    def valid_insights(cls, v: Any) -> list:
        return [x for x in v[:16] if isinstance(x, dict)] if isinstance(v, list) else []

    npc_updates: list[NpcPatch] = Field(default_factory=list)
    # Turn metadata
    stm_summary: str = ""
    event: dict[str, Any] = Field(default_factory=dict)

    @field_validator("event", mode="before")
    @classmethod
    def valid_event(cls, value: Any) -> dict:
        return value if isinstance(value, dict) else {}

    choices: list[str] = Field(default_factory=list)
    major_intervention_flag: bool = False

    @field_validator(
        "add_rings",
        "add_soul_bones",
        "remove_soul_bones",
        "add_special_talents",
        "remove_special_talents",
        "status_tags_add",
        "status_tags_remove",
        "quests_upsert",
        "quests_remove",
        "npc_updates",
        mode="before",
    )
    @classmethod
    def coerce_none_list(cls, v: Any) -> Any:
        return [] if v is None else v

    @field_validator("mod_patches", mode="before")
    @classmethod
    def coerce_none_mod_patches(cls, v: Any) -> Any:
        return {} if not isinstance(v, dict) else v

    @field_validator("soul_power_delta", "mp_delta", "cultivation_progress_delta", "gold_delta", mode="before")
    @classmethod
    def coerce_int_delta(cls, v: Any) -> int:
        if v is None or v == "":
            return 0
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return 0

    @field_validator("inventory_patch", mode="before")
    @classmethod
    def coerce_none_inventory_patch(cls, v: Any) -> Any:
        return {} if v is None else v

    @field_validator("stm_summary", mode="before")
    @classmethod
    def coerce_none_str(cls, v: Any) -> str:
        return "" if v is None else str(v)

    @field_validator("choices", mode="before")
    @classmethod
    def coerce_choices(cls, v: Any) -> list[str]:
        if not isinstance(v, list):
            return []
        out: list[str] = []
        for item in v:
            if isinstance(item, str) and item.strip():
                out.append(item.strip())
            elif isinstance(item, dict):
                txt = item.get("text") or item.get("label") or item.get("action") or ""
                if str(txt).strip():
                    out.append(str(txt).strip())
        return out


class GMStatePatchRequest(BaseModel):
    expected_revision: int | None = Field(None, ge=0)
    name: str | None = None
    title: str | None = None
    long_lore: str | None = None
    profile: CharacterProfile | None = None
    avatar_config: AvatarConfig | None = None
    soul_bones: list[SoulBoneItem] | None = None
    special_talents: list[SpecialTalentItem] | None = None
    status_tags: list[str] | None = None
    enable_douluo: bool | None = None
    douluo_state: DouluoState | None = None
    mod_states: dict[str, dict[str, Any]] | None = None
    gold_coins: int | None = None
    categorized_inventory: CategorizedInventory | None = None
    current_date: str | None = None
    time_of_day: str | None = None
    season: str | None = None
    weather: str | None = None
    current_location: str | None = None
    scene_summary: str | None = None

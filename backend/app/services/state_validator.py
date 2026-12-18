from __future__ import annotations

import json
import re
from typing import Any

from app.mods.registry import (
    apply_all_mod_patches,
    merge_douluo_overrides,
    normalize_all_mod_states,
)
from app.schemas.character import (
    QUALITY_GRADE_LABELS,
    CharacterCreatePayload,
    ConsumableItem,
    DouluoState,
    RingColor,
    SoulRing,
    StateClerkOutput,
)
from app.schemas.mod import DouluoRuleOverride

MAX_NORMAL_SOUL_POWER_GAIN = 2
MAX_TURN_CULTIVATION_GAIN = 45
MAX_OVERFLOW_PROGRESS = 200

QUALITY_CULTIVATION_MULTIPLIER: dict[str, float] = {
    "D": 0.72,
    "C": 0.90,
    "B": 1.00,
    "A": 1.20,
    "S": 1.45,
    "SS": 1.75,
}

REALM_DIFFICULTY_DIVISOR: dict[int, float] = {
    0: 1.0,   # 1-10
    1: 1.4,   # 11-20
    2: 2.0,   # 21-30
    3: 2.8,   # 31-40
    4: 3.8,   # 41-50
    5: 5.2,   # 51-60
    6: 7.0,   # 61-70
    7: 9.5,   # 71-80
    8: 13.0,  # 81-90
    9: 18.0,  # 91-100
}


def extract_and_clean_json(raw_text: str) -> dict[str, Any]:
    """Strip markdown fences, extract outermost JSON object, and repair trailing commas."""
    text = raw_text.strip()
    if not text:
        raise ValueError("模型返回为空，无法解析 JSON")

    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError("返回文本中未找到有效的 JSON 对象")
    candidate = text[start : end + 1]

    repaired = re.sub(r",\s*([}\]])", r"\1", candidate)
    parsed = json.loads(repaired)
    if not isinstance(parsed, dict):
        raise ValueError("JSON 根节点必须是对象")
    return parsed


def ring_color_from_age(age: int) -> RingColor:
    if age < 100:
        return "white"
    if age < 1000:
        return "yellow"
    if age < 10000:
        return "purple"
    if age < 100000:
        return "black"
    if age < 1000000:
        return "red"
    return "gold"


RING_COLOR_ZH: dict[str, str] = {
    "white": "十年白环",
    "yellow": "百年黄环",
    "purple": "千年紫环",
    "black": "万年黑环",
    "red": "十万年红环",
    "gold": "百万年金环",
}

DEFAULT_RING_AGE_BY_SLOT: dict[int, int] = {
    1: 400,
    2: 750,
    3: 1600,
    4: 4500,
    5: 13000,
    6: 26000,
    7: 45000,
    8: 75000,
    9: 100000,
}

COLOR_AGE_BOUNDS: dict[str, tuple[int, int, int]] = {
    "white": (10, 99, 80),
    "yellow": (100, 999, 420),
    "purple": (1000, 9999, 1800),
    "black": (10000, 99999, 15000),
    "red": (100000, 999999, 100000),
    "gold": (1000000, 10000000, 1000000),
}

_FALLBACK_BEAST_BY_COLOR: dict[str, list[str]] = {
    "white": ["十年孤狼", "十年风狒狒", "十年铁甲蚁"],
    "yellow": ["百年曼陀罗蛇", "百年疾风魔狼", "百年赤炎豹", "百年碧磷蛇"],
    "purple": ["千年人面魔蛛", "千年紫电魔豹", "千年暗金恐爪熊幼崽", "千年青影毒蟒"],
    "black": ["万年大地之王", "万年鬼虎", "万年暗魔邪神虎", "万年泰坦巨猿亚种"],
    "red": ["十万年柔骨魅兔", "十万年泰坦巨猿", "十万年暗魔邪神虎"],
    "gold": ["百万年天梦冰蚕", "百万年深海魔鲸王"],
}


def expected_initial_ring_count(soul_power: int, is_awakening_start: bool = False) -> int:
    """
    Compute canonical initial ring count for a starting character:
    - Awakening start (e.g. Lv.10 innate full soul power or Lv.20 innate full soul power): ALWAYS 0 rings.
    - Lv.0-10: 0 rings.
    - Lv.11-20: 1 ring; Lv.21-30: 2 rings; ...; Lv.91-100: 9 rings.
    """
    if is_awakening_start or soul_power <= 10:
        return 0
    return min(9, (soul_power - 1) // 10)


def canonical_age_for_ring(slot_index: int, color: str | None = None) -> int:
    """Choose a canonical integer ring age matching both the slot index and optional player-specified color."""
    slot = max(1, min(9, int(slot_index or 1)))
    slot_default = DEFAULT_RING_AGE_BY_SLOT.get(slot, 100000)
    col = str(color or "auto").strip().lower()
    if col in COLOR_AGE_BOUNDS:
        lo, hi, fallback_age = COLOR_AGE_BOUNDS[col]
        if lo <= slot_default <= hi:
            return slot_default
        # Slot-scaled canonical picks when player intentionally picks an越级/低配 color
        if col == "white":
            return min(95, 30 + slot * 10)
        if col == "yellow":
            return min(920, 320 + slot * 150)
        if col == "purple":
            return min(8800, 1200 + (slot - 1) * 900)
        if col == "black":
            return min(88000, 11000 + (slot - 1) * 8000)
        if col == "red":
            return 100000 + max(0, slot - 1) * 10000
        if col == "gold":
            return 1000000
        return fallback_age
    return slot_default


def _fallback_ring_source(color: str, slot_index: int, attributes: list[str] | None = None) -> str:
    pool = _FALLBACK_BEAST_BY_COLOR.get(color, _FALLBACK_BEAST_BY_COLOR["yellow"])
    base = pool[(slot_index - 1) % len(pool)]
    if attributes:
        attr0 = str(attributes[0]).strip()
        if attr0 and len(attr0) <= 3 and attr0 not in ("无属性", "无"):
            tier_prefix = {
                "white": "十年",
                "yellow": "百年",
                "purple": "千年",
                "black": "万年",
                "red": "十万年",
                "gold": "百万年",
            }.get(color, "百年")
            return f"{tier_prefix}{attr0}系魂兽"
    return base


def _fallback_ring_skill(ms_name: str, slot_index: int, color: str, ms_type: str = "") -> tuple[str, str]:
    clean_name = (ms_name or "武魂").strip()
    color_label = RING_COLOR_ZH.get(color, "魂环")
    if slot_index == 7:
        return (
            f"{clean_name}真身",
            f"释放第七魂技·{clean_name}武魂真身，全属性与既有魂技威能大幅增幅。",
        )
    slot_cn = ["一", "二", "三", "四", "五", "六", "七", "八", "九"][min(8, max(0, slot_index - 1))]
    if "辅助" in ms_type or "食物" in ms_type or "治疗" in ms_type:
        verbs = ["增幅", "祝福", "清心", "护佑", "灵愈", "共鸣", "真身", "领域增幅", "神佑"]
        v = verbs[min(8, max(0, slot_index - 1))]
        return (
            f"{clean_name}·{v}",
            f"引动第{slot_cn}枚{color_label}之力，为己方目标施加「{clean_name}」系{v}效果。",
        )
    if "控制" in ms_type:
        verbs = ["束缚", "滞缓", "缠袭", "困阵", "禁锢", "震慑", "真身", "领域压制", "绝域"]
        v = verbs[min(8, max(0, slot_index - 1))]
        return (
            f"{clean_name}·{v}",
            f"引动第{slot_cn}枚{color_label}之力，以「{clean_name}」施展控制系魂技限制敌手行动。",
        )
    if "敏攻" in ms_type:
        verbs = ["瞬影", "疾袭", "连斩", "分身", "破风", "裂空", "真身", "极影杀", "寂灭闪"]
        v = verbs[min(8, max(0, slot_index - 1))]
        return (
            f"{clean_name}·{v}",
            f"引动第{slot_cn}枚{color_label}之力，爆发高速突进与精准连击打击要害。",
        )
    verbs = ["初鸣", "破势", "裂芒", "狂袭", "斩岳", "惊涛", "真身", "碎星", "天罚"]
    v = verbs[min(8, max(0, slot_index - 1))]
    return (
        f"{clean_name}·{v}",
        f"引动第{slot_cn}枚{color_label}之力，凝聚「{clean_name}」锋芒发动强力魂技。",
    )


def ensure_initial_rings_deterministic(
    character: CharacterCreatePayload,
    *,
    is_awakening_start: bool = False,
    enabled_mods: list[str] | None = None,
) -> CharacterCreatePayload:
    """
    Deterministic safety net for initial soul rings:
    1. Respects MOD `block_soul_rings` and `ms.ringless` — never attaches rings to them.
    2. Respects `is_awakening_start=True` (e.g., Lv.10 or Lv.20 innate full soul power awakening start) —
       never auto-attaches rings when `is_awakening_start` is True!
    3. For any player-provided partial rings (e.g., color-only with age=0, or age-only without skill/source),
       fills missing age/color/source/skill_name/skill_desc while strictly preserving all player-supplied fields.
    4. For non-awakening starts with `soul_power > 10`, ensures the primary non-ringless martial soul has
       at least `expected_initial_ring_count(soul_power, False)` complete canonical rings.
    """
    copy = character.model_copy(deep=True)
    if not copy.enable_douluo:
        return copy

    active_mods = list(enabled_mods or [])
    override = merge_douluo_overrides(active_mods, copy, copy.mod_states)
    if override.block_soul_rings:
        copy.douluo_state = normalize_douluo_state(copy.douluo_state, override)
        return copy

    expected = expected_initial_ring_count(copy.douluo_state.soul_power, is_awakening_start)

    # 1. Normalize & complete any existing (possibly player-entered partial) rings on non-ringless martial souls
    for ms in copy.douluo_state.martial_souls:
        if ms.ringless:
            continue
        for idx, ring in enumerate(ms.rings, start=1):
            ring.index = idx
            if ring.age <= 0:
                ring.age = canonical_age_for_ring(idx, ring.color)
            ring.color = ring_color_from_age(ring.age)
            if not ring.source.strip():
                ring.source = _fallback_ring_source(ring.color, idx, ms.attributes)
            fb_name, fb_desc = _fallback_ring_skill(ms.name, idx, ring.color, ms.type)
            if not ring.skill_name.strip():
                ring.skill_name = fb_name
            if not ring.skill_desc.strip():
                ring.skill_desc = fb_desc

    # 2. If non-awakening start with soul_power > 10, fill missing rings up to `expected` on primary ringed martial soul
    if expected > 0:
        primary_ms = next((ms for ms in copy.douluo_state.martial_souls if not ms.ringless), None)
        if primary_ms is not None and len(primary_ms.rings) < expected:
            for slot in range(len(primary_ms.rings) + 1, expected + 1):
                age = canonical_age_for_ring(slot, "auto")
                color = ring_color_from_age(age)
                fb_name, fb_desc = _fallback_ring_skill(primary_ms.name, slot, color, primary_ms.type)
                primary_ms.rings.append(
                    SoulRing(
                        index=slot,
                        age=age,
                        color=color,
                        source=_fallback_ring_source(color, slot, primary_ms.attributes),
                        skill_name=fb_name,
                        skill_desc=fb_desc,
                    )
                )

    copy.douluo_state = normalize_douluo_state(copy.douluo_state, override)
    return copy


def max_mp_from_soul_power(soul_power: int) -> int:
    """
    V0.0.3+ Tiered Nonlinear Integer Soul Power (MP) Pool:
      Lv 0  (非魂师/无魂力) -> 0
      Lv 1-10  魂士   -> 50 .. 95    (+5/lv)
      Lv 11-20 魂师   -> 120 .. 210  (+10/lv)
      Lv 21-30 大魂师 -> 250 .. 385  (+15/lv)
      Lv 31-40 魂尊   -> 450 .. 630  (+20/lv)
      Lv 41-50 魂宗   -> 750 .. 1020 (+30/lv)
      Lv 51-60 魂王   -> 1200 .. 1650 (+50/lv)
      Lv 61-70 魂帝   -> 2000 .. 2900 (+100/lv)
      Lv 71-80 魂圣   -> 3500 .. 5300 (+200/lv)
      Lv 81-90 魂斗罗 -> 6500 .. 9200 (+300/lv)
      Lv 91-99 封号   -> 12000 .. 20000 (+1000/lv)
      Lv 100   成神   -> 30000
    """
    sp = max(0, min(100, int(soul_power)))
    if sp == 0:
        return 0
    if sp >= 100:
        return 30000
    tiers: list[tuple[int, int, int]] = [
        (1, 50, 5),
        (11, 120, 10),
        (21, 250, 15),
        (31, 450, 20),
        (41, 750, 30),
        (51, 1200, 50),
        (61, 2000, 100),
        (71, 3500, 200),
        (81, 6500, 300),
        (91, 12000, 1000),
    ]
    tier_idx = min(9, (sp - 1) // 10)
    start_lv, base_mp, step = tiers[tier_idx]
    return base_mp + (sp - start_lv) * step


def compute_rank_title(
    soul_power: int,
    is_bottleneck: bool,
    bottleneck_label: str = "瓶颈",
) -> str:
    if soul_power <= 0:
        return "无魂力"
    if soul_power <= 10:
        base = "魂士"
    elif soul_power <= 20:
        base = "一环魂师"
    elif soul_power <= 30:
        base = "二环大魂师"
    elif soul_power <= 40:
        base = "三环魂尊"
    elif soul_power <= 50:
        base = "四环魂宗"
    elif soul_power <= 60:
        base = "五环魂王"
    elif soul_power <= 70:
        base = "六环魂帝"
    elif soul_power <= 80:
        base = "七环魂圣"
    elif soul_power <= 90:
        base = "八环魂斗罗"
    else:
        base = "九环封号斗罗"
    if bottleneck_label and bottleneck_label != "魂环瓶颈":
        # Strip ring count prefix when a MOD replaces soul rings
        ringless_titles = {
            "魂士": "魂士",
            "一环魂师": "魂师",
            "二环大魂师": "大魂师",
            "三环魂尊": "魂尊",
            "四环魂宗": "魂宗",
            "五环魂王": "魂王",
            "六环魂帝": "魂帝",
            "七环魂圣": "魂圣",
            "八环魂斗罗": "魂斗罗",
            "九环封号斗罗": "封号斗罗",
        }
        base = ringless_titles.get(base, base)
        if soul_power >= 100 and not is_bottleneck:
            base = "无我神境"
        return f"{base}（{bottleneck_label}）" if is_bottleneck else base
    return f"{base}（瓶颈）" if is_bottleneck else base


def _has_ringed_martial_soul(state: DouluoState) -> bool:
    if not state.martial_souls:
        return True
    return any(not ms.ringless for ms in state.martial_souls)


def _max_ring_count_on_ringed_souls(state: DouluoState) -> int:
    ringed = [ms for ms in state.martial_souls if not ms.ringless]
    if not ringed:
        return 0
    return max(len(ms.rings) for ms in ringed)


def _is_at_bottleneck(
    state: DouluoState,
    override: DouluoRuleOverride | None = None,
) -> bool:
    if override and override.custom_bottleneck_levels:
        levels = sorted(set(override.custom_bottleneck_levels))
        unlocked = int(override.unlocked_bottleneck_count or 0)
        return any(state.soul_power >= lv and unlocked <= idx for idx, lv in enumerate(levels))

    if not _has_ringed_martial_soul(state):
        return False
    return _max_ring_count_on_ringed_souls(state) < min(9, state.soul_power // 10)


def _next_locked_bottleneck_cap(
    current_sp: int,
    state: DouluoState,
    override: DouluoRuleOverride | None = None,
) -> int | None:
    """Return the lowest locked bottleneck level strictly >= current_sp, or None if unrestricted."""
    if override and override.custom_bottleneck_levels:
        levels = sorted(set(override.custom_bottleneck_levels))
        unlocked = int(override.unlocked_bottleneck_count or 0)
        for idx, lv in enumerate(levels):
            if lv >= current_sp and unlocked < idx + 1:
                return lv
        return None
    if _has_ringed_martial_soul(state):
        next_cap = (_max_ring_count_on_ringed_souls(state) + 1) * 10
        if next_cap < 100:
            return max(current_sp, next_cap)
    return None


def _quality_multiplier(state: DouluoState) -> float:
    if not state.martial_souls:
        return 1.0
    mults = [QUALITY_CULTIVATION_MULTIPLIER.get(ms.quality_grade, 1.0) for ms in state.martial_souls]
    best = max(mults)
    # Slight synergy bonus for twin/multi martial souls
    if len(state.martial_souls) >= 2:
        best += 0.10
    return best


def normalize_douluo_state(
    state: DouluoState,
    override: DouluoRuleOverride | None = None,
) -> DouluoState:
    """Enforce ring colors, quality labels, small-number MP pool, cultivation bounds, and bottleneck."""
    copy = state.model_copy(deep=True)
    copy.soul_power = max(0, min(100, copy.soul_power))

    for ms in copy.martial_souls:
        ms.quality_label = QUALITY_GRADE_LABELS.get(ms.quality_grade, ms.quality_label or "高级武魂")
        for idx, ring in enumerate(ms.rings, start=1):
            ring.index = idx
            if ring.age > 0:
                ring.color = ring_color_from_age(ring.age)

    copy.is_bottleneck = _is_at_bottleneck(copy, override)
    bn_label = override.bottleneck_label if override else "魂环瓶颈"
    copy.rank_title = compute_rank_title(copy.soul_power, copy.is_bottleneck, bn_label)

    computed_max_mp = max_mp_from_soul_power(copy.soul_power)
    prev_max = copy.max_mp
    copy.max_mp = computed_max_mp
    if copy.current_mp is None:
        copy.current_mp = computed_max_mp
    else:
        if prev_max is not None and 0 < prev_max <= 24 and computed_max_mp > 24:
            # Seamless V0.0.2 -> V0.0.3 proportional migration from old 4-24 small pool
            ratio = max(0.0, min(1.0, float(copy.current_mp) / max(1.0, float(prev_max))))
            copy.current_mp = int(round(ratio * computed_max_mp))
        elif prev_max is not None and computed_max_mp > prev_max:
            # On rank advancement, also grant the newly gained max_mp
            copy.current_mp += computed_max_mp - prev_max
        copy.current_mp = max(0, min(computed_max_mp, int(copy.current_mp)))

    copy.cultivation_progress = max(0, min(100, int(copy.cultivation_progress)))
    copy.overflow_progress = max(0, min(MAX_OVERFLOW_PROGRESS, int(copy.overflow_progress)))
    if copy.soul_power >= 100 and not copy.is_bottleneck:
        copy.cultivation_progress = 100
        copy.overflow_progress = 0

    return copy


def _apply_cultivation_gain(
    ds: DouluoState,
    gain_pct: int,
    *,
    release_overflow: bool = False,
    override: DouluoRuleOverride | None = None,
) -> tuple[DouluoState, list[str]]:
    """
    Advance `cultivation_progress` by `gain_pct` (can be 0 when only releasing overflow).
    - Auto-levels up whenever progress reaches 100% and character is not blocked by a bottleneck.
    - At a bottleneck (standard 10-level or MOD custom bottleneck), locks level and banks excess progress (cap 200%).
    - When `release_overflow=True` (after absorbing a ring or clearing a MOD bottleneck), drains banked `overflow_progress`.
    """
    notes: list[str] = []
    copy = normalize_douluo_state(ds, override)
    if copy.soul_power >= 100 and not copy.is_bottleneck:
        return copy, notes

    bn_label = override.bottleneck_label if override else "魂环瓶颈"
    bn_hint = override.bottleneck_hint if override else "吸收魂环后将释放突破"

    start_lv = copy.soul_power
    total_pool = copy.cultivation_progress + max(0, gain_pct)
    if release_overflow and not copy.is_bottleneck and copy.overflow_progress > 0:
        banked = copy.overflow_progress
        copy.overflow_progress = 0
        total_pool += banked
        notes.append(f"冲破{bn_label}，释放此前暂存的 +{banked}% 溢出修为。")

    while True:
        copy.is_bottleneck = _is_at_bottleneck(copy, override)
        if copy.soul_power >= 100 and not copy.is_bottleneck:
            copy.cultivation_progress = 100
            copy.overflow_progress = 0
            break
        if copy.is_bottleneck:
            if total_pool > 100:
                excess = total_pool - 100
                new_overflow = min(MAX_OVERFLOW_PROGRESS, copy.overflow_progress + excess)
                added_overflow = new_overflow - copy.overflow_progress
                copy.overflow_progress = new_overflow
                copy.cultivation_progress = 100
                if added_overflow > 0:
                    notes.append(
                        f"已达 {copy.soul_power} 级{bn_label}，多余修为暂存 +{added_overflow}%（当前暂存 {copy.overflow_progress}%/{MAX_OVERFLOW_PROGRESS}%），{bn_hint}。"
                    )
            else:
                copy.cultivation_progress = max(0, min(100, total_pool))
            break

        if total_pool >= 100:
            total_pool -= 100
            copy.soul_power += 1
            if copy.soul_power >= 100:
                copy.soul_power = 100
                if _is_at_bottleneck(copy, override):
                    copy.cultivation_progress = 100
                    notes.append(f"魂力已触及 100 级{bn_label}，{bn_hint}")
                    break
                copy.cultivation_progress = 100
                copy.overflow_progress = 0
                break
            if _is_at_bottleneck(copy, override):
                if total_pool > 0:
                    copy.overflow_progress = min(MAX_OVERFLOW_PROGRESS, copy.overflow_progress + total_pool)
                copy.cultivation_progress = 100
                notes.append(f"魂力已突破至 {copy.soul_power} 级{bn_label}，{bn_hint}")
                break
        else:
            copy.cultivation_progress = max(0, total_pool)
            break

    copy = normalize_douluo_state(copy, override)
    if copy.soul_power > start_lv:
        notes.insert(0, f"修炼水到渠成，魂力由 {start_lv} 级提升至 {copy.soul_power} 级（{copy.rank_title}）！")
    return copy, notes


def advance_cultivation_by_days(
    state: DouluoState,
    days: int,
    activity_desc: str = "",
    override: DouluoRuleOverride | None = None,
) -> tuple[DouluoState, str]:
    """
    Deterministic background cultivation progression for time-skip / retreat (World Tick).
    """
    copy = normalize_douluo_state(state, override)
    if days <= 0 or (copy.soul_power >= 100 and not copy.is_bottleneck):
        return copy, ""

    innate_factor = 0.5 + max(0, min(20, copy.innate_soul_power)) * 0.12
    quality_mult = _quality_multiplier(copy)
    tier = min(9, max(0, (max(1, copy.soul_power) - 1) // 10))
    realm_div = REALM_DIFFICULTY_DIVISOR.get(tier, 5.0)

    act = activity_desc or ""
    if any(k in act for k in ("闭关", "苦修", "冥想", "鲸胶", "仙草", "拟态", "修炼")):
        act_mult = 1.65
        act_label = "闭关潜修"
    elif any(k in act for k in ("猎魂", "历练", "实战", "斗魂", "特训", "考核")):
        act_mult = 1.25
        act_label = "实战历练"
    else:
        act_mult = 0.80
        act_label = "日常吐纳"

    base_daily = 1.35
    raw_gain = days * base_daily * innate_factor * quality_mult * act_mult / realm_div
    gain_pct = max(1, int(round(raw_gain)))

    before_lv = copy.soul_power
    before_prog = copy.cultivation_progress
    before_ov = copy.overflow_progress
    updated, notes = _apply_cultivation_gain(copy, gain_pct, release_overflow=False, override=override)

    # Full rest / time skip also restores small-number MP pool
    updated.current_mp = updated.max_mp

    summary_head = (
        f"历经 {days} 日「{act_label}」，修炼进度 +{gain_pct}%"
        f"（Lv.{before_lv} {before_prog}% → Lv.{updated.soul_power} {updated.cultivation_progress}%"
        + (f"，暂存溢出 {updated.overflow_progress}%" if updated.overflow_progress > before_ov else "")
        + "），剩余魂力已完全恢复。"
    )
    if notes:
        return updated, summary_head + " " + " ".join(notes)
    return updated, summary_head


def apply_state_patch(
    character: CharacterCreatePayload,
    patch: StateClerkOutput,
    *,
    enabled_mods: list[str] | None = None,
    turn_context: dict[str, Any] | None = None,
) -> tuple[CharacterCreatePayload, list[str]]:
    """Apply validated Delta Patch onto character and all enabled MODs without clobbering untouched static fields."""
    active_mods = list(enabled_mods or [])
    ctx = dict(turn_context or {})
    updated = character.model_copy(deep=True)
    warnings: list[str] = []

    # 0. Pre-check MOD rule overrides & apply MOD patches first (so clearing a MOD bottleneck like Mind Demon unlocks Douluo progress in the same turn!)
    pre_override = merge_douluo_overrides(active_mods, updated, updated.mod_states)
    if active_mods:
        updated, mod_warnings = apply_all_mod_patches(
            active_mods,
            updated,
            patch.mod_patches,
            ctx,
        )
        warnings.extend(mod_warnings)
    post_override = merge_douluo_overrides(active_mods, updated, updated.mod_states)
    bottleneck_cleared_by_mod = (
        (post_override.unlocked_bottleneck_count or 0) > (pre_override.unlocked_bottleneck_count or 0)
    )

    tags = list(updated.status_tags)

    # 1. Standard Douluo Track Rules (with MOD rule overrides)
    if updated.enable_douluo:
        ds = normalize_douluo_state(updated.douluo_state, post_override)
        was_blocked = ds.is_bottleneck
        for ring_patch in patch.add_rings:
            if post_override.block_soul_rings:
                warnings.append(post_override.block_soul_rings_reason or "当前 MOD 禁止吸收魂环。")
                continue
            name = ring_patch.martial_soul_name.strip()
            if name:
                targets = [ms for ms in ds.martial_souls if ms.name == name]
            else:
                targets = [ms for ms in ds.martial_souls if not ms.ringless]
            if len(targets) != 1:
                warnings.append(f"无法唯一确定目标武魂「{name or '未指定'}」，已忽略新增魂环。")
                continue
            target_ms = targets[0]
            if target_ms.ringless:
                warnings.append(f"武魂「{target_ms.name}」为无魂环特殊武魂，已忽略新增魂环补丁。")
                continue

            next_index = len(target_ms.rings) + 1
            if next_index > min(9, ds.soul_power // 10):
                warnings.append(f"当前 {ds.soul_power} 级无法给「{target_ms.name}」增加第 {next_index} 环。")
                continue
            target_ms.rings.append(
                SoulRing(
                    index=next_index,
                    age=ring_patch.age,
                    color=ring_color_from_age(ring_patch.age),
                    source=ring_patch.source,
                    skill_name=ring_patch.skill_name,
                    skill_desc=ring_patch.skill_desc,
                )
            )

        # Re-evaluate bottleneck after adding any rings or clearing a MOD bottleneck
        ds = normalize_douluo_state(ds, post_override)
        unlocked_this_turn = (was_blocked or bottleneck_cleared_by_mod) and not ds.is_bottleneck

        # Direct level delta (e.g., absorbing ring, defeating mind demon, or miraculous herb)
        delta = patch.soul_power_delta
        if delta > 0:
            if ds.is_bottleneck and not unlocked_this_turn:
                warnings.append(
                    f"当前处于 {ds.soul_power} 级{post_override.bottleneck_label}，已拦截 +{delta} 魂力增幅（{post_override.bottleneck_hint}）。"
                )
                delta = 0
            elif not unlocked_this_turn and delta > MAX_NORMAL_SOUL_POWER_GAIN:
                warnings.append(
                    f"单回合常规魂力增幅 +{delta} 超出安全上限，已自动限制为 +{MAX_NORMAL_SOUL_POWER_GAIN}。"
                )
                delta = MAX_NORMAL_SOUL_POWER_GAIN

        if delta != 0:
            next_power = ds.soul_power + delta
            if delta > 0:
                next_cap = _next_locked_bottleneck_cap(ds.soul_power, ds, post_override)
                if next_cap is not None and next_power > next_cap:
                    warnings.append(
                        f"魂力已触及 {next_cap} 级{post_override.bottleneck_label}，{post_override.bottleneck_hint}"
                    )
                    next_power = next_cap
            ds.soul_power = max(0, min(100, next_power))
            ds = normalize_douluo_state(ds, post_override)

        # Cultivation progress delta & bottleneck overflow release
        prog_delta = patch.cultivation_progress_delta
        if prog_delta > MAX_TURN_CULTIVATION_GAIN and not unlocked_this_turn:
            warnings.append(
                f"单回合修炼进度增幅 +{prog_delta}% 超出常规上限，已钳制为 +{MAX_TURN_CULTIVATION_GAIN}%。"
            )
            prog_delta = MAX_TURN_CULTIVATION_GAIN
        if prog_delta < 0:
            ds.cultivation_progress = max(0, ds.cultivation_progress + prog_delta)
        elif prog_delta > 0 or (unlocked_this_turn and ds.overflow_progress > 0):
            ds, cult_notes = _apply_cultivation_gain(
                ds,
                max(0, prog_delta),
                release_overflow=unlocked_this_turn,
                override=post_override,
            )
            warnings.extend(cult_notes)

        # Tiered Remaining Soul Power (MP) delta & overdraft handling
        max_mp = ds.max_mp if ds.max_mp is not None else max_mp_from_soul_power(ds.soul_power)
        cur_mp = ds.current_mp if ds.current_mp is not None else max_mp
        if max_mp <= 0:
            ds.current_mp = 0
        else:
            if patch.mp_set is not None:
                new_mp = int(patch.mp_set)
            else:
                new_mp = cur_mp + int(patch.mp_delta)

            if new_mp < 0:
                warnings.append(
                    f"⚡ 剩余魂力不足（透支 {-new_mp} 点），已记为 0 并附加「魂力透支」状态，需冥想/休整恢复！"
                )
                ds.current_mp = 0
                if "魂力透支" not in tags:
                    tags.append("魂力透支")
            elif new_mp > max_mp:
                ds.current_mp = max_mp
            else:
                ds.current_mp = new_mp

            if ds.current_mp >= max(15, int(max_mp * 0.30)) and "魂力透支" in tags and patch.mp_delta > 0:
                tags.remove("魂力透支")

        updated.douluo_state = normalize_douluo_state(ds, post_override)

    # 1a. Soul Bones delta (respecting MOD block_soul_bones)
    if patch.remove_soul_bones:
        rm_bones = set(patch.remove_soul_bones)
        updated.soul_bones = [
            b for b in updated.soul_bones if b.name not in rm_bones and b.slot not in rm_bones
        ]
    for bone in patch.add_soul_bones:
        if not bone.name.strip():
            continue
        if post_override.block_soul_bones:
            warnings.append(post_override.block_soul_bones_reason or f"当前 MOD 禁止融合魂骨，已拦截「{bone.name}」。")
            continue
        if bone.slot == "external":
            existing_idx = next(
                (i for i, b in enumerate(updated.soul_bones) if b.slot == "external" and b.name == bone.name),
                None,
            )
        else:
            existing_idx = next(
                (i for i, b in enumerate(updated.soul_bones) if b.slot == bone.slot),
                None,
            )
        if existing_idx is not None:
            updated.soul_bones[existing_idx] = bone
        else:
            updated.soul_bones.append(bone)

    # 1b. Native Special Talents delta (Domains / Physiques / Techniques / Soul Bones)
    if patch.remove_special_talents:
        rm_tal = set(patch.remove_special_talents)
        updated.special_talents = [t for t in updated.special_talents if t.name not in rm_tal]
    for tal in patch.add_special_talents:
        if not tal.name.strip():
            continue
        existing_idx = next((i for i, t in enumerate(updated.special_talents) if t.name == tal.name), None)
        if existing_idx is not None:
            updated.special_talents[existing_idx] = tal
        else:
            updated.special_talents.append(tal)

    # 2. Re-normalize MOD states after Douluo level changes (e.g., triggering 20-level Mind Demon flag!)
    if active_mods:
        updated.mod_states = normalize_all_mod_states(active_mods, updated.mod_states, updated)

    # 3. Shared Status Tags, Gold & Categorized Inventory
    for t in patch.status_tags_remove:
        if t in tags:
            tags.remove(t)
    for t in patch.status_tags_add:
        if t and t not in tags:
            tags.append(t)
    updated.status_tags = tags

    if patch.gold_delta != 0:
        new_gold = updated.gold_coins + patch.gold_delta
        if new_gold < 0:
            warnings.append("金魂币不足，已钳制为 0。")
            new_gold = 0
        updated.gold_coins = new_gold

    inv = updated.categorized_inventory
    ip = patch.inventory_patch

    if ip.remove_soul_tools:
        rm = set(ip.remove_soul_tools)
        inv.soul_tools = [x for x in inv.soul_tools if x.name not in rm]
    for item in ip.add_soul_tools:
        if not any(x.name == item.name for x in inv.soul_tools):
            inv.soul_tools.append(item)

    if ip.remove_equipment:
        rm = set(ip.remove_equipment)
        inv.equipment = [x for x in inv.equipment if x.name not in rm]
    for item in ip.add_equipment:
        if not any(x.name == item.name for x in inv.equipment):
            inv.equipment.append(item)

    if ip.remove_consumables:
        rm = set(ip.remove_consumables)
        inv.consumables = [x for x in inv.consumables if x.name not in rm]
    for item in ip.update_consumables:
        existing = next((x for x in inv.consumables if x.name == item.name), None)
        if item.quantity_delta is not None:
            delta = item.quantity_delta
            if existing is not None:
                existing.quantity = max(0, existing.quantity + delta)
                if item.desc:
                    existing.desc = item.desc
                if existing.quantity == 0:
                    inv.consumables = [x for x in inv.consumables if x.name != item.name]
            elif delta > 0:
                inv.consumables.append(ConsumableItem(name=item.name, quantity=delta, desc=item.desc))
            continue

        qty = 1 if item.quantity is None else item.quantity
        if qty < 0:
            # Tolerate LLMs outputting a negative consumption delta in `quantity` (e.g. -1)
            if existing is not None:
                existing.quantity = max(0, existing.quantity + qty)
                if item.desc:
                    existing.desc = item.desc
                if existing.quantity == 0:
                    inv.consumables = [x for x in inv.consumables if x.name != item.name]
        elif existing is not None:
            existing.quantity = max(0, qty)
            if item.desc:
                existing.desc = item.desc
            if existing.quantity == 0:
                inv.consumables = [x for x in inv.consumables if x.name != item.name]
        elif qty > 0:
            inv.consumables.append(ConsumableItem(name=item.name, quantity=qty, desc=item.desc))

    if ip.remove_tokens:
        rm = set(ip.remove_tokens)
        inv.tokens = [x for x in inv.tokens if x.name not in rm]
    for item in ip.add_tokens:
        if not any(x.name == item.name for x in inv.tokens):
            inv.tokens.append(item)

    return updated, warnings

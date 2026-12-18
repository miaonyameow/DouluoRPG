from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.schemas.character import (
    QUALITY_GRADE_LABELS,
    MartialSoul,
    SoulBoneItem,
    SoulRing,
    SpecialTalentItem,
)

SOUL_BONE_SLOT_LABELS: dict[str, str] = {
    "head": "头部魂骨",
    "torso": "躯干魂骨",
    "left_arm": "左臂魂骨",
    "right_arm": "右臂魂骨",
    "left_leg": "左腿魂骨",
    "right_leg": "右腿魂骨",
    "external": "外附魂骨",
}


def ring_color_from_age(age: int) -> str:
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


def rank_title_for_level(soul_power: int, ring_count: int = 0) -> str:
    sp = max(0, min(100, int(soul_power)))
    if sp <= 0:
        return "凡人"
    if sp <= 10:
        return "魂士"
    if sp <= 20:
        return "一环魂师" if ring_count >= 1 else "魂师"
    if sp <= 30:
        return "大魂师"
    if sp <= 40:
        return "魂尊"
    if sp <= 50:
        return "魂宗"
    if sp <= 60:
        return "魂王"
    if sp <= 70:
        return "魂帝"
    if sp <= 80:
        return "魂圣"
    if sp <= 90:
        return "魂斗罗"
    if sp <= 94:
        return "封号斗罗"
    if sp <= 98:
        return "超级斗罗"
    if sp == 99:
        return "极限斗罗"
    return "百级成神"


def _normalize_ring(raw: Any, fallback_index: int) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    try:
        idx = max(1, int(raw.get("index") or fallback_index))
    except (TypeError, ValueError):
        idx = fallback_index
    try:
        age = max(0, int(raw.get("age") or 0))
    except (TypeError, ValueError):
        age = 0
    ring = SoulRing.model_validate(
        {
            "index": idx,
            "age": age,
            "color": raw.get("color") or "auto",
            "source": str(raw.get("source") or "").strip()[:80],
            "skill_name": str(raw.get("skill_name") or "").strip()[:80],
            "skill_desc": str(raw.get("skill_desc") or "").strip()[:260],
        }
    )
    dumped = ring.model_dump()
    if dumped["color"] == "auto":
        dumped["color"] = ring_color_from_age(dumped["age"] or 400)
    return dumped


def _normalize_martial_soul(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or "").strip()[:40]
    if not name:
        return None
    raw_rings = raw.get("rings")
    rings: list[dict[str, Any]] = []
    if isinstance(raw_rings, list):
        for i, rr in enumerate(raw_rings[:10], start=1):
            norm_r = _normalize_ring(rr, i)
            if norm_r is not None:
                rings.append(norm_r)
    rings.sort(key=lambda x: x["index"])

    ms = MartialSoul.model_validate(
        {
            "name": name,
            "type": str(raw.get("type") or "").strip()[:60],
            "quality_grade": raw.get("quality_grade") or "A",
            "quality_label": str(raw.get("quality_label") or "").strip(),
            "attributes": raw.get("attributes") or [],
            "traits": str(raw.get("traits") or "").strip()[:260],
            "description": str(raw.get("description") or "").strip()[:260],
            "ringless": bool(raw.get("ringless", False)),
            "rings": [],
            "innate_skills": [
                str(x).strip()[:40]
                for x in (raw.get("innate_skills") or [])
                if str(x).strip()
            ][:12],
        }
    )
    dumped = ms.model_dump()
    if not dumped["quality_label"]:
        dumped["quality_label"] = QUALITY_GRADE_LABELS.get(dumped["quality_grade"], "高级武魂")
    dumped["rings"] = rings
    return dumped


def _normalize_soul_bone(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or "").strip()[:60]
    if not name:
        return None
    try:
        age = max(100, int(raw.get("age") or 10000))
    except (TypeError, ValueError):
        age = 10000
    bone = SoulBoneItem.model_validate(
        {
            "slot": raw.get("slot") or "external",
            "name": name,
            "age": age,
            "source": str(raw.get("source") or "").strip()[:60],
            "skill_name": str(raw.get("skill_name") or "").strip()[:80],
            "skill_desc": str(raw.get("skill_desc") or "").strip()[:260],
        }
    )
    return bone.model_dump()


def _normalize_talent(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or "").strip()[:60]
    if not name:
        return None
    tal = SpecialTalentItem.model_validate(
        {
            "name": name,
            "category": raw.get("category") or "体质/机缘",
            "grade": str(raw.get("grade") or "").strip()[:20],
            "source": str(raw.get("source") or "").strip()[:60],
            "desc": str(raw.get("desc") or "").strip()[:260],
        }
    )
    return tal.model_dump()


def normalize_combat_profile(raw: Any, fallback: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict) or not raw:
        raw = deepcopy(fallback)

    try:
        sp = max(0, min(100, int(raw.get("soul_power", fallback.get("soul_power", 11)))))
    except (TypeError, ValueError):
        sp = int(fallback.get("soul_power", 11))

    ms_raw = raw.get("martial_souls")
    if isinstance(ms_raw, list):
        martial_souls = [m for m in (_normalize_martial_soul(x) for x in ms_raw[:4]) if m is not None]
    else:
        martial_souls = deepcopy(fallback.get("martial_souls", []))

    if not martial_souls and fallback.get("martial_souls"):
        martial_souls = deepcopy(fallback["martial_souls"])

    sb_raw = raw.get("soul_bones")
    if isinstance(sb_raw, list):
        soul_bones = [b for b in (_normalize_soul_bone(x) for x in sb_raw[:12]) if b is not None]
    else:
        soul_bones = deepcopy(fallback.get("soul_bones", []))

    st_raw = raw.get("special_talents")
    if isinstance(st_raw, list):
        special_talents = [t for t in (_normalize_talent(x) for x in st_raw[:24]) if t is not None]
    else:
        special_talents = deepcopy(fallback.get("special_talents", []))

    total_rings = sum(len(ms.get("rings") or []) for ms in martial_souls)
    rank_title = str(raw.get("rank_title") or "").strip()[:30] or rank_title_for_level(sp, total_rings)

    return {
        "soul_power": sp,
        "rank_title": rank_title,
        "martial_souls": martial_souls,
        "soul_bones": soul_bones,
        "special_talents": special_talents,
    }


def apply_combat_patch(
    profile: dict[str, Any],
    patch: dict[str, Any],
    target_name: str,
) -> tuple[dict[str, Any], list[str]]:
    """Apply incremental LLM or GM combat updates to a companion/NPC combat_profile."""
    if not isinstance(patch, dict) or not patch:
        return profile, []

    p = deepcopy(profile)
    warnings: list[str] = []

    # 1. Soul power level
    prev_sp = int(p.get("soul_power", 11))
    new_sp = prev_sp
    if patch.get("soul_power") is not None:
        try:
            new_sp = max(0, min(100, int(patch["soul_power"])))
        except (TypeError, ValueError):
            pass
    elif patch.get("soul_power_delta"):
        try:
            delta = int(patch["soul_power_delta"])
            delta = max(-5, min(10, delta))
            new_sp = max(0, min(100, prev_sp + delta))
        except (TypeError, ValueError):
            pass

    if new_sp != prev_sp:
        p["soul_power"] = new_sp
        total_rings = sum(len(ms.get("rings") or []) for ms in p.get("martial_souls", []))
        p["rank_title"] = str(patch.get("rank_title") or "").strip() or rank_title_for_level(new_sp, total_rings)
        if new_sp > prev_sp:
            warnings.append(f"✦ {target_name}魂力提升至 Lv.{new_sp}（{p['rank_title']}）。")
    elif patch.get("rank_title"):
        p["rank_title"] = str(patch["rank_title"]).strip()[:30]

    # 2. Martial souls add/upsert & remove
    raw_add_ms = patch.get("add_martial_souls")
    if isinstance(raw_add_ms, list):
        for item in raw_add_ms:
            norm_ms = _normalize_martial_soul(item)
            if not norm_ms:
                continue
            existing = next((m for m in p["martial_souls"] if m["name"] == norm_ms["name"]), None)
            if existing is not None:
                if norm_ms["type"]:
                    existing["type"] = norm_ms["type"]
                if norm_ms["traits"]:
                    existing["traits"] = norm_ms["traits"]
                if norm_ms["description"]:
                    existing["description"] = norm_ms["description"]
                if norm_ms["attributes"]:
                    existing["attributes"] = norm_ms["attributes"]
                if norm_ms["innate_skills"]:
                    for sk in norm_ms["innate_skills"]:
                        if sk not in existing["innate_skills"]:
                            existing["innate_skills"].append(sk)
                for r in norm_ms["rings"]:
                    if not any(er["index"] == r["index"] for er in existing["rings"]):
                        existing["rings"].append(r)
                existing["rings"].sort(key=lambda x: x["index"])
            else:
                p["martial_souls"].append(norm_ms)
                warnings.append(f"✦ {target_name}觉醒/记录新武魂：【{norm_ms['name']}】。")

    raw_rem_ms = patch.get("remove_martial_souls")
    if isinstance(raw_rem_ms, list) and raw_rem_ms:
        rem_set = {str(x).strip() for x in raw_rem_ms if str(x).strip()}
        p["martial_souls"] = [m for m in p["martial_souls"] if m["name"] not in rem_set]

    # 3. Rings add & remove
    raw_add_rings = patch.get("add_rings")
    if isinstance(raw_add_rings, list):
        for item in raw_add_rings:
            if not isinstance(item, dict):
                continue
            ms_name = str(item.get("martial_soul_name") or item.get("martial_soul") or "").strip()
            target_ms = None
            if ms_name:
                target_ms = next((m for m in p["martial_souls"] if m["name"] == ms_name), None)
            if target_ms is None and p["martial_souls"]:
                target_ms = p["martial_souls"][0]
            if target_ms is None:
                continue
            next_idx = max((r["index"] for r in target_ms["rings"]), default=0) + 1
            norm_r = _normalize_ring(item, next_idx)
            if not norm_r:
                continue
            existing_r = next((r for r in target_ms["rings"] if r["index"] == norm_r["index"]), None)
            if existing_r is not None:
                existing_r.update(norm_r)
            else:
                target_ms["rings"].append(norm_r)
                target_ms["rings"].sort(key=lambda x: x["index"])
                warnings.append(
                    f"✦ {target_name}【{target_ms['name']}】新增第{norm_r['index']}魂环"
                    f"（{norm_r['age']}年 · {norm_r['skill_name'] or '魂技已记录'}）。"
                )

    raw_rem_ring = patch.get("remove_ring")
    if isinstance(raw_rem_ring, dict):
        ms_name = str(raw_rem_ring.get("martial_soul_name") or "").strip()
        try:
            r_idx = int(raw_rem_ring.get("index") or 0)
        except (TypeError, ValueError):
            r_idx = 0
        if r_idx > 0:
            for m in p["martial_souls"]:
                if not ms_name or m["name"] == ms_name:
                    m["rings"] = [r for r in m["rings"] if r["index"] != r_idx]

    # 4. Soul bones add & remove
    raw_add_bones = patch.get("add_soul_bones")
    if isinstance(raw_add_bones, list):
        for item in raw_add_bones:
            norm_b = _normalize_soul_bone(item)
            if not norm_b:
                continue
            existing_b = next((b for b in p["soul_bones"] if b["name"] == norm_b["name"]), None)
            if existing_b is not None:
                existing_b.update(norm_b)
            else:
                p["soul_bones"].append(norm_b)
                warnings.append(f"✦ {target_name}融合魂骨：【{norm_b['name']}】。")

    raw_rem_bones = patch.get("remove_soul_bones")
    if isinstance(raw_rem_bones, list) and raw_rem_bones:
        rem_set = {str(x).strip() for x in raw_rem_bones if str(x).strip()}
        p["soul_bones"] = [b for b in p["soul_bones"] if b["name"] not in rem_set]

    # 5. Special talents / skills add & remove
    raw_add_tals = patch.get("add_special_talents")
    if isinstance(raw_add_tals, list):
        for item in raw_add_tals:
            norm_t = _normalize_talent(item)
            if not norm_t:
                continue
            existing_t = next((t for t in p["special_talents"] if t["name"] == norm_t["name"]), None)
            if existing_t is not None:
                existing_t.update(norm_t)
            else:
                p["special_talents"].append(norm_t)
                warnings.append(f"✦ {target_name}掌握天赋/特殊技能：【{norm_t['name']}】。")

    raw_rem_tals = patch.get("remove_special_talents")
    if isinstance(raw_rem_tals, list) and raw_rem_tals:
        rem_set = {str(x).strip() for x in raw_rem_tals if str(x).strip()}
        p["special_talents"] = [t for t in p["special_talents"] if t["name"] not in rem_set]

    total_rings = sum(len(ms.get("rings") or []) for ms in p.get("martial_souls", []))
    if not p.get("rank_title"):
        p["rank_title"] = rank_title_for_level(p["soul_power"], total_rings)

    return p, warnings


def format_combat_profile_for_prompt(profile: dict[str, Any]) -> str:
    """Compact summary of martial souls, rings, soul bones, and special talents for L4 prompt injection."""
    sp = profile.get("soul_power", 11)
    rank = profile.get("rank_title") or rank_title_for_level(sp)
    lines = [f"- 魂力修为：Lv.{sp}（{rank}）"]

    ms_list = profile.get("martial_souls") or []
    if ms_list:
        ms_parts: list[str] = []
        for ms in ms_list:
            rings = ms.get("rings") or []
            if rings:
                r_str = "；".join(
                    f"第{r['index']}环({r['age']}年·{r.get('skill_name') or '未详'})"
                    for r in rings
                )
            else:
                r_str = "暂无魂环"
            ms_parts.append(f"{ms['name']}（{ms.get('quality_grade', 'A')}级 · {r_str}）")
        lines.append("- 武魂与魂环魂技：" + " ｜ ".join(ms_parts))

    bones = profile.get("soul_bones") or []
    if bones:
        b_str = "、".join(
            f"{b['name']}（{SOUL_BONE_SLOT_LABELS.get(b.get('slot', 'external'), '魂骨')}·{b['age']}年"
            + (f"·{b['skill_name']}" if b.get("skill_name") else "")
            + "）"
            for b in bones
        )
        lines.append(f"- 魂骨：{b_str}")
    else:
        lines.append("- 魂骨：暂无")

    tals = profile.get("special_talents") or []
    if tals:
        t_str = "、".join(
            f"{t['name']}({t.get('category', '天赋')})" for t in tals[:10]
        )
        lines.append(f"- 天赋/特殊技能：{t_str}")

    return "\n".join(lines)

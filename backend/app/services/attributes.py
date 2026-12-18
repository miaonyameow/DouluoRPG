from app.mods.registry import active_mods
from app.services.dice import STATS

LINKS = ("强攻 力量 重锤", "防御 体魄 兽", "敏攻 敏捷 速度", "精神 控制 幻", "悟性 智慧", "魅力 辅助 治疗")
SLOTS = {
    "head": "精神",
    "torso": "体魄",
    "left_arm": "力量",
    "right_arm": "力量",
    "left_leg": "敏捷",
    "right_leg": "敏捷",
    "external": "悟性",
}


def sheet(state):
    hero = state.character
    ds = hero.douluo_state
    souls = " ".join(m.type + " " + m.name + " " + m.traits for m in ds.martial_souls)
    gear = hero.categorized_inventory.equipment
    mods = [m.growth_bonuses(hero) for m in active_mods(state.save.enabled_mods)]
    rows = {}
    for stat, keys in zip(STATS, LINKS):
        parts = {
            "根基": 10,
            "变异": len(ds.growth.mutations) if stat == "精神" else 0,
            "境界": min(5, ds.soul_power // 15),
            "先天": min(2, ds.innate_soul_power // 5) if stat in ("精神", "悟性") else 0,
            "武魂": 2 if any(key in souls for key in keys.split()) else 0,
            "锻炼": min(6, max(0, ds.growth.training.get(stat, 0)) // 10),
            "天赋": min(2, sum(stat in t.name + t.desc for t in hero.special_talents)),
            "装备": min(2, sum(stat in t.name + t.effect for t in gear)),
            "魂骨": min(4, 2 * sum(SLOTS.get(t.slot) == stat for t in hero.soul_bones)),
            "MOD": min(6, max(-6, sum(m.get(stat, 0) for m in mods))),
        }
        score = sum(parts.values())
        rows[stat] = {
            "score": score,
            "bonus": min(8, (score - 10) // 2),
            "sources": " · ".join(k + f"{v:+}" for k, v in parts.items() if v),
        }
    return rows


def pressure(level, target):
    return max(-6, min(6, (level // 10 - target // 10) * 2)) if target else 0


def difficulty(state):
    return {"剧情": 3, "标准": 0, "硬核": -3}[state.character.douluo_state.growth.difficulty]

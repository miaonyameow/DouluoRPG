"""A hunt belongs to one martial soul and ring slot until abandoned or absorbed."""

from app.mods.registry import merge_douluo_overrides
from app.schemas.character import AddRingPatch
from app.services.attributes import sheet
from app.services.growth import attempt, card

BEASTS = (("岩甲龟", "防御", "岩甲护身"), ("幽影豹", "敏捷", "瞬影突袭"), ("冰晶藤", "控制", "寒藤缠缚"))
AGES = (400, 750, 1700, 4500, 10000, 18000, 30000, 50000, 80000)


def hunts(state):
    hero = state.character
    ds = hero.douluo_state
    hunt = ds.growth.hunt
    if hunt:
        yield card("猎魂", "结束猎魂", "放弃当前目标与准备", kind="hunt_leave")
    if merge_douluo_overrides(state.save.enabled_mods, hero, hero.mod_states).block_soul_rings:
        return
    for index, soul in enumerate(ds.martial_souls):
        slot = len(soul.rings)
        if soul.ringless or slot >= min(9, ds.soul_power // 10):
            continue
        for i, (beast, trait, skill) in enumerate(BEASTS):
            age = int(AGES[slot] * (0.8, 1, 1.2)[i])
            target = {
                "index": index,
                "slot": slot,
                "beast": beast,
                "age": age,
                "skill": skill,
                "soul": soul.name,
            }
            where = f"{soul.name} · 第{slot + 1}环 · {age} 年{beast}"
            if not hunt:
                yield attempt(
                    state,
                    "猎魂",
                    "追踪" + where,
                    "勘察巢穴与退路",
                    "精神",
                    9 + i,
                    kind="hunt_track",
                    target=target,
                )
            elif hunt["target"] == target:
                guarded = hunt.get("guard", False)
                if not guarded:
                    yield card(
                        "猎魂",
                        "邀请护法",
                        "5 金魂币 · 狩猎及吸收获得优势",
                        kind="hunt_guard",
                        cost=5,
                        disabled=hero.gold_coins < 5,
                    )
                if hunt["stage"] == "found":
                    yield attempt(
                        state,
                        "猎魂",
                        "狩猎" + where,
                        "魂力 -6，失败增加疲劳",
                        "力量",
                        11 + i,
                        int(guarded),
                        kind="hunt_fight",
                        mp=-6,
                        disabled=(ds.current_mp or 0) < 6,
                    )
                else:
                    affinity = 2 if trait in (soul.type + soul.traits + "".join(soul.attributes)) else 0
                    spirit = sheet(state)["精神"]["bonus"] // 2
                    yield attempt(
                        state,
                        "猎魂",
                        "吸收" + where,
                        f"契合 +{affinity} · 精神 +{spirit} · {skill} · 严重失败丢失魂环",
                        "体魄",
                        10 + i * 3,
                        int(guarded),
                        kind="hunt_absorb",
                        target=target,
                        bonuses={"契合": affinity, "精神": spirit},
                    )


def hunt_result(r, state):
    hunt = dict(state.character.douluo_state.growth.hunt)
    kind = r["kind"]
    ok = r["grade"] >= 2
    if kind == "hunt_leave":
        hunt.clear()
    elif kind == "hunt_guard":
        hunt["guard"] = True
    elif ok and kind == "hunt_track":
        hunt = {"target": r["target"], "stage": "found"}
    elif ok and kind == "hunt_fight":
        hunt["stage"] = "defeated"
    elif kind == "hunt_absorb" and (ok or not r["grade"]):
        hunt.clear()
    r["hunt"] = hunt
    r["fatigue"] = 25 if r["grade"] == 2 else 15 if not ok else 0
    r["note"] = r["title"] + (f" · 疲劳 +{r['fatigue']}" if r["fatigue"] else "")
    return r


def commit_hunt(r, hero, patch):
    ds = hero.douluo_state
    ds.growth.hunt = r["hunt"]
    if r["kind"] == "hunt_absorb" and r["grade"] >= 2:
        t = r["target"]
        patch.add_rings = [
            AddRingPatch(
                martial_soul_name=t["soul"],
                age=t["age"],
                source=t["beast"],
                skill_name=t["skill"],
                skill_desc="源于" + t["beast"],
            )
        ]
        # A full bar held at the cap pays for this level, not a second one.
        if ds.is_bottleneck and ds.cultivation_progress == 100:
            ds.cultivation_progress = 0
        patch.soul_power_delta = int(ds.is_bottleneck)

"""Fate is charged only on successful commit; failed streams reuse their reservation."""

from fastapi import HTTPException

from app.schemas.character import SoulBoneItem
from app.services import dice


def enrich(r, state):
    g = state.character.douluo_state.growth
    kind = r["kind"]
    reward = (
        kind == "hunt_absorb"
        and r["grade"] >= 2
        or kind == "research"
        and r["progress"] == 100
        or r.get("won")
        and g.victories % 5 == 4
    )
    if reward and g.fate < 5:
        r["award"] = 1
        r["note"] += " · 命运点 +1"
    killed = kind == "hunt_fight" and r["grade"] >= 2
    if not killed and not (kind == "train" and r["days"] >= 7):
        return r
    n = dice.die(100)
    r["d100"] = n
    r["dry"] = 0 if n <= 5 or g.dry >= 19 else g.dry + 1
    if r["dry"]:
        return r
    if killed and not any(b.slot == "external" for b in state.character.soul_bones):
        target = g.hunt["target"]
        r["bone"] = {
            "slot": "external",
            "age": target["age"],
            "source": target["beast"],
            "name": target["beast"] + "外附魂骨",
            "skill_name": "野性直觉",
        }
        text = r["bone"]["name"]
    elif n <= 2 and len(g.mutations) < 3 and state.character.douluo_state.martial_souls:
        text = r["mutation"] = ("星辉共鸣", "寒潮共鸣", "雷鸣共鸣")[len(g.mutations)]
    else:
        before = r.get("gain", 0)
        r["gain"] = min(45, before + 8)
        text = f"顿悟，额外进度 +{r['gain'] - before}%"
    r["note"] += " · 机缘「" + text + "」"
    return r


def apply(r, hero, patch):
    g = hero.douluo_state.growth
    if r.get("rerolled"):
        if g.fate <= 0:
            raise ValueError("命运点不足")
        g.fate -= 1
    g.fate = min(5, g.fate + r.get("award", 0))
    g.dry = r.get("dry", g.dry)
    if "bone" in r:
        patch.add_soul_bones.append(SoulBoneItem(**r["bone"]))
    if "mutation" in r:
        g.mutations.append(r["mutation"])
        hero.douluo_state.martial_souls[0].attributes.append(r["mutation"])


def eligible(r):
    return bool(r.get("faces") and not r.get("hidden") and not r.get("rerolled") and r["grade"] < 3)


def reroll(state, old, action, expected, turn, mid):
    from app.services.growth import execute, select

    if not eligible(old) or not state.character.douluo_state.growth.fate:
        raise HTTPException(409, "仅可为有命运点的本回合公开失败或代价结果重掷一次。")

    def create():
        if old.get("kind") == "combat":
            from app.services.conflict import fight

            r = fight(
                action,
                state,
                old.get("before", {}),
                old.get("aid"),
                {old.get("enemy_name"): old["mode"]} if old.get("countered") else {},
            )
        elif old.get("kind") == "service":
            from app.services.society import outcome

            r = outcome(dice.roll(old["stat"], old["dc"], old["bonuses"]), old["entry"], state)
        elif old.get("kind"):
            r = execute(select(action, state), state)
        else:
            r = dice.roll(
                old["stat"],
                old["dc"],
                old["bonuses"],
                advantage=old["edge"] > 0,
                disadvantage=old["edge"] < 0,
            )
        r.update(rerolled=True, original_faces=old["faces"])
        r["note"] = "命运重掷 -1 · " + r.get("note", "")
        return r

    return dice.reserve(state.save.id, expected, turn, "fate:" + str(mid), create)

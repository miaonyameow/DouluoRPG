"""System actions are regenerated from the save. Players never submit reward amounts."""

import re
from app.services.world_clock import advance

from fastapi import HTTPException

from app.services import dice
from app.services.attributes import difficulty, sheet


def card(group, title, hint, **values):
    return dict(group=group, title=title, hint=hint, action="【成长】" + title, **values)


def practice(state):
    hero = state.character
    ds = hero.douluo_state
    g = ds.growth
    yield card(
        "修炼",
        "扎营休息",
        "恢复 40% 魂力，疲劳 -45，休息 1 天",
        kind="rest",
        days=1,
        fatigue=-45,
        mp=max(1, int((ds.max_mp or 0) * 0.4)),
    )
    if g.fatigue >= 90 or ds.soul_power >= 100:
        return
    wisdom = sheet(state)["悟性"]["bonus"]
    for label, days, stat, scale in [
        ("静心修炼", 1, "精神", 1),
        ("负重训练", 3, "力量", 0.7),
        ("淬体训练", 3, "体魄", 0.7),
        ("身法实战", 3, "敏捷", 0.7),
        ("精神冥想", 7, "精神", 1),
        ("游学论道", 7, "魅力", 0.8),
        ("拟态修炼", 7, "悟性", 1.35),
        ("闭关修炼", 30, "悟性", 1),
    ]:
        if ds.is_bottleneck and ds.overflow_progress >= 200 and ds.cultivation_progress >= 100:
            continue
        cost = 7 if label == "拟态修炼" else 0
        if cost and not re.search("学院|拟态|训练场", state.save.current_location):
            continue
        duration = min(days, max(1, (100 - g.fatigue) // 2))
        if any(q.status == "active" for q in state.save.quests):
            duration = min(duration, 7)
        factor = (
            (1 + ds.innate_soul_power * 0.025 + wisdom * 0.04)
            * (1 - g.fatigue / 180)
            / (1 + ds.soul_power / 55)
        )
        rate = max(0.2, scale * factor)
        cap = 45
        if ds.soul_power % 10 == 9:
            cap = max(1, 100 - ds.cultivation_progress)
            duration = min(duration, max(1, int(cap / rate)))
        base = min(cap, max(1, round(rate * duration)))
        high = min(cap, base + min(5, duration))
        work = min(100 - g.fatigue, 2 * duration)
        title = label if days == 1 else f"{label} · {days}天"
        hint = f"实际 {duration} 天 · 进度 +{base}～{high}% · {stat}训练 +{duration} · 疲劳 +{work}"
        if ds.is_bottleneck:
            hint += " · 满额后暂存修为"
        if duration < days:
            hint += " · 提前停下（任务、疲劳或瓶颈）"
        if cost:
            hint += " · 7 金魂币"
        yield card(
            "修炼",
            title,
            hint,
            kind="train",
            days=duration,
            focus=stat,
            cost=cost,
            fatigue=work,
            base=base,
            high=high,
            disabled=hero.gold_coins < cost,
        )


def attempt(state, group, name, hint, stat, dc, edge=0, **kw):
    bonuses = {
        "难度": difficulty(state),
        "属性": sheet(state)[stat]["bonus"],
        "疲劳": -(state.character.douluo_state.growth.fatigue // 40),
    }
    bonuses.update(kw.pop("bonuses", {}))
    odds = dice.chance(dc, sum(bonuses.values()), edge)
    effect = ("劣势", "普通", "优势")[edge + 1]
    return card(
        group,
        name,
        f"{stat} DC {dc} · {effect} · 完全成功 {odds:g}% · {hint}",
        stat=stat,
        dc=dc,
        bonuses=bonuses,
        edge=edge,
        **kw,
    )


def cards(state):
    if state.character.enable_douluo:
        from app.services.duel import tactics
        from app.services.hunting import hunts

        yield from tactics(state)
        if state.character.douluo_state.growth.duel:
            return
        yield from practice(state)
        yield from hunts(state)
        from app.services.techniques import skills

        yield from skills(state)


def select(action, state):
    if action in ("静心修炼", "扎营休息") and state.character.enable_douluo:
        action = "【成长】" + action
    if not state.character.enable_douluo and action.startswith("【成长】"):
        raise HTTPException(409, "当前角色未开启魂师成长。")
    if not action.startswith("【成长】"):
        return None
    choice = next((c for c in cards(state) if c["action"] == action), None)
    if action.startswith("【成长】研究｜") and not state.character.douluo_state.growth.duel:
        from app.services.techniques import project

        fields = action.split("｜")
        if len(fields) == 3:
            choice = project(state, fields[1].strip(), fields[2].strip())
    if not choice or choice.get("disabled"):
        raise HTTPException(409, "当前条件无法执行，请查看魂师成长页的疲劳、资源和可用行动。")
    return choice


def execute(c, state):
    from app.services.fortune import enrich

    return enrich(_execute(c, state), state)


def _execute(c, state):
    result = {**c, "hidden": False, "outcome": "完成", "grade": 3}
    if c.get("stat"):
        result.update(
            dice.roll(c["stat"], c["dc"], c["bonuses"], advantage=c["edge"] > 0, disadvantage=c["edge"] < 0)
        )
    if c["kind"] == "duel":
        from app.services.duel import exchange

        return exchange(result, state)
    if c["kind"] in ("drill", "research"):
        from app.services.techniques import study

        return study(result, state)
    if c["kind"].startswith("hunt"):
        from app.services.hunting import hunt_result

        return hunt_result(result, state)
    result["date"] = advance(state.save.current_date, c["days"])
    if c["kind"] == "train":
        result["gain"] = min(c["high"], c["base"] + min(c["days"], dice.die(6) - 1))
    result["note"] = c["title"] + f" · {c['days']} 天 · 疲劳 {c['fatigue']:+}"
    return result


def settle(result, patch, hero):
    g = hero.douluo_state.growth
    # Core awards only originate in the stored action result.
    patch.add_special_talents.clear()
    patch.add_rings.clear()
    patch.add_soul_bones.clear()
    patch.soul_power_delta = 0
    patch.cultivation_progress_delta = result.get("gain", 0)
    patch.mp_set = None
    patch.mp_delta = result.get("mp", 0)
    patch.gold_delta = -result.get("cost", 0)
    patch.current_date = result.get("date") or patch.current_date
    g.fatigue = min(100, max(0, g.fatigue + result.get("fatigue", 0)))
    if result["kind"]=="routine":
        from app.services.routine import apply
        apply(result,g)
    if focus := result.get("focus"):
        g.training[focus] = min(60, g.training.get(focus, 0) + result["days"])

    if result["kind"].startswith("hunt"):
        from app.services.hunting import commit_hunt

        commit_hunt(result, hero, patch)

    if result["kind"] == "duel":
        g.duel = result["next_duel"]
        g.victories += int(result.get("won", False))
        if skill := result.get("skill"):
            g.mastery[skill] = min(100, g.mastery.get(skill, 0) + 3)
    # Skills are learned in the same transaction as their MP cost.
    if result["kind"] in ("drill", "research"):
        from app.services.techniques import learn

        learn(result, hero.douluo_state)

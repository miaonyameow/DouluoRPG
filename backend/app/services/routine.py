"""Batch uneventful days inside one normal, rewindable turn."""

from fastapi import HTTPException
from app.services.world_clock import advance, ordinal
from app.services.attributes import sheet
from app.services.techniques import techniques


def simulate(state, data, action):
    hero = state.character
    ds = hero.douluo_state
    g = ds.growth
    if not hero.enable_douluo or g.duel:
        raise HTTPException(409, "请先结束切磋并确认已开启魂师成长")
    try:
        _, total, week = action.split("｜")
        total = int(total)
        if not 1 <= total <= 90 or len(week) != 7 or set(week) - set("修体技课休"):
            raise ValueError
    except ValueError as exc:
        raise HTTPException(422, "请从生活页重新选择日程") from exc
    start = ordinal(state.save.current_date)
    if not start or not advance(state.save.current_date, 1):
        raise HTTPException(409, "请先在场景中确定年月")
    from app.services.lives import options

    rules = options(data)
    deadline = start + total + 1
    if rules["重要消息暂停"]:
        from app.services.incidents import deadline as next_window

        event_day = next_window(data, start)
        deadline = min(deadline, event_day)
        for item in data["queue"]:
            if item["kind"] == "寄信":
                deadline = min(deadline, item["day"] * 2 - ordinal(item["sent"]))
            elif item.get("pause", True) and item["day"] > start:
                deadline = min(deadline, item["day"])
        if rules["主动来信"] and any(
            n.known_by_player and (n.is_favorite or n.affinity >= 20) and n.life_status == "alive"
            for n in state.npcs
        ):
            deadline = min(deadline, max(start + 1, data.get("last_letter", start) + 30))
    fatigue = g.fatigue
    mp = ds.current_mp or 0
    cap = ds.max_mp or 0
    skill = next(iter(techniques(ds)), None)
    # Fixed-point carry prevents daily submissions from gaining extra progress through rounding.
    carry = data.get("practice_carry", 0)
    gain = 0
    training = g.training.get("悟性", 0)
    score = sheet(state)["悟性"]["score"]
    counts = dict.fromkeys("修体技课休", 0)
    reason = ""
    for n in range(1, total + 1):
        k = week[(n - 1) % 7]
        if k == "技" and not skill:
            k = "体"
        if fatigue >= 80 or (k == "技" and mp < 3):
            k = "休"
        counts[k] += 1
        if k == "休":
            mp = min(cap, mp + max(1, int(cap * 0.4)))
            fatigue = max(0, fatigue - 45)
        else:
            if k == "技":
                mp -= 3
            before = min(60, training + counts["课"] - (k == "课"))
            wisdom = min(8, (score + before // 10 - training // 10 - 10) // 2)
            level = ds.soul_power + int(not ds.is_bottleneck and ds.cultivation_progress + gain >= 100)
            speed = (1 + ds.innate_soul_power * 0.025 + wisdom * 0.04) / (1 + level / 55)
            carry += round(10000 * speed * (1 - fatigue / 180) * dict(修=1, 体=0.7, 课=0.65, 技=0.35)[k])
            step, carry = divmod(carry, 10000)
            gain += step
            fatigue = min(100, fatigue + (5 if k == "技" else 2))
        if start + n >= deadline:
            reason = "世事有变，请查看人间志" if start + n == event_day else "有新消息或约定到期"
        elif (
            not ds.is_bottleneck
            and ds.soul_power % 10 == 9
            and ds.cultivation_progress + round(gain) >= 100
        ):
            reason = "抵达魂环瓶颈"
        elif gain >= 44:
            reason = "阶段修炼已满"
        if reason:
            break
    rest = total - n
    i = n % 7
    next_plan = f"【生活计划】｜{rest}｜{week[i:] + week[:i]}" if rest else ""
    note = f"生活计划 · {n} 天，休整 {counts['休']} 天，演练 {counts['技']} 天"
    if rest:
        note += f" · {reason}，剩余 {rest} 天"
    return dict(
        kind="routine",
        grade=3,
        hidden=False,
        note=note,
        outcome=reason or "完成",
        date=advance(state.save.current_date, n),
        days=n,
        mp=mp - (ds.current_mp or 0),
        fatigue=fatigue - g.fatigue,
        gain=min(45, gain),
        carry=carry,
        counts=counts,
        skill=skill,
        resume=next_plan,
    )


def apply(r, g):
    for k, stat in zip("修体课", "精神 体魄 悟性".split()):
        g.training[stat] = min(60, g.training.get(stat, 0) + r["counts"][k])
    if r["skill"]:
        s = r["skill"]
        g.mastery[s] = min(100, g.mastery.get(s, 0) + r["counts"]["技"] * 4)

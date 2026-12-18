from fastapi import HTTPException

from app.services.growth import attempt, card


def techniques(ds):
    return list(
        dict.fromkeys(
            name
            for soul in ds.martial_souls
            for name in [*soul.innate_skills, *(r.skill_name for r in soul.rings)]
            if name
        )
    )


def rank(value):
    return ("初学", "熟练", "精通", "圆满")[sum(value >= n for n in (25, 60, 100))]


def skills(state):
    ds = state.character.douluo_state
    g = ds.growth
    for skill in techniques(ds):
        score = g.mastery.get(skill, 0)
        yield card(
            "魂技",
            "演练 · " + skill,
            f"{rank(score)} {score}/100 · 魂力 -3 · 疲劳 +5 · 每 25 点获得战斗加值",
            kind="drill",
            skill=skill,
            mp=-3,
            disabled=score >= 100 or (ds.current_mp or 0) < 3 or g.fatigue >= 95,
        )
    for name, progress in g.research.items():
        if progress < 100 and name in g.designs and ds.martial_souls:
            yield project(state, name, g.designs[name])


def project(state, name, idea):
    ds = state.character.douluo_state
    g = ds.growth
    if (
        not ds.martial_souls
        or not 1 <= len(name) <= 18
        or not 2 <= len(idea) <= 100
        or name in techniques(ds)
        or g.designs.get(name, idea) != idea
        or (name not in g.research and len(g.research) >= 24)
    ):
        raise HTTPException(409, "需有武魂，使用新名称与有效构思。已有课题请在魂技页继续，最多 24 项。")
    progress = g.research.get(name, 0)
    return attempt(
        state,
        "魂技",
        "自创 · " + name,
        f"{progress}/100 · {idea} · 魂力 -5 · 失败也积累经验",
        "悟性",
        16,
        kind="research",
        skill=name,
        idea=idea,
        mp=-5,
        bonuses={"基础": min(3, max(g.mastery.values(), default=0) // 25)},
        disabled=(ds.current_mp or 0) < 5 or g.fatigue >= 90,
    )


def study(r, state):
    g = state.character.douluo_state.growth
    name = r["skill"]
    research = r["kind"] == "research"
    before = (g.research if research else g.mastery).get(name, 0)
    gain = (5, 8, 13, 20, 27, 35)[r["grade"]] if research else 12
    r["progress"] = min(100, before + gain)
    r["fatigue"] = 8 if research else 5
    if research and r["grade"] < 2:
        r["progress"] = min(99, r["progress"])
    r["note"] = r["title"] + f" · {before} → {r['progress']}/100"
    if research:
        r["note"] += " · 已领悟，追加至主武魂" if r["progress"] == 100 else " · 尚未掌握"
    return r


def learn(r, ds):
    name = r["skill"]
    if r["kind"] == "drill":
        ds.growth.mastery[name] = r["progress"]
    else:
        ds.growth.research[name] = r["progress"]
        ds.growth.designs[name] = r["idea"]
        if r["progress"] == 100 and name not in techniques(ds):
            ds.martial_souls[0].innate_skills.append(name)

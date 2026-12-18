"""Resolve personal efforts on elapsed game days, without scaling with the hero."""

import re
from app.services import dice

OPTIONS = (
    "自主成长",
    "允许死亡",
    "原作偏离",
    "等待主角",
    "多维关系",
    "主动来信",
    "世界脉冲",
    "重要消息暂停",
    "险境频发",
)
PRESETS = {
    name: dict(zip(OPTIONS, map(bool, flags)))
    for name, flags in [
        ("主角传奇", (1, 0, 0, 1, 1, 1, 1, 1, 0)),
        ("真实大陆", (1, 1, 1, 0, 1, 1, 1, 1, 0)),
        ("命运无常", (1, 1, 1, 0, 1, 1, 1, 0, 1)),
    ]
}


def options(data):
    return {**PRESETS["真实大陆"], **data.get("settings", {})}


def tier(row):
    if row["is_favorite"]:
        return "S"
    if not row["known_by_player"]:
        return "C"
    return "A" if abs(row["affinity"]) >= 20 or row["relationship"] not in ("", "初识") else "B"


ARCHETYPES = (
    ("青藤", "束缚", "精神"),
    ("岩甲", "护体", "体魄"),
    ("风羽", "疾行", "敏捷"),
    ("赤刃", "斩击", "力量"),
    ("灵泉", "疗愈", "悟性"),
    ("鸣琴", "共鸣", "魅力"),
)


def profile(row, life):
    seed = sum((i + 1) * ord(ch) for i, ch in enumerate(row["name"] if "name" in row.keys() else "无名"))
    desc = row["power_desc"]
    power = re.search(r"(?<!\d)(\d{1,3})\s*级", desc)
    if power:
        life["level"] = max(life.get("level", 0), min(100, int(power[1])))
    level = life.get("level", 0)
    soul, skill, stat = ARCHETYPES[seed % len(ARCHETYPES)]
    explicit = re.search(r"武魂[：:为 ]+([\u4e00-\u9fff]{1,6})", desc)
    life.setdefault("style", stat)
    life.setdefault("talent", 2 + seed % 9)
    life.setdefault("martial", explicit[1] if explicit else soul)
    life.setdefault(
        "attributes", {s: 10 + (s == stat) * 3 + (seed // (j + 1)) % 3 for j, s in enumerate(dice.STATS)}
    )
    life.setdefault("funds", 8)
    life.setdefault("fatigue", 0)
    life.setdefault("injury", 0)
    life.setdefault("rings", max(0, (level - 1) // 10))
    life["rings"] = max(life["rings"], max(0, (level - 1) // 10))
    life.setdefault("skills", [])
    while len(life["skills"]) < life["rings"]:
        slot = len(life["skills"]) + 1
        life["skills"].append(
            dict(
                name=life["martial"] + skill + str(slot),
                age=[350, 710, 1450, 4100, 10800, 18000, 35000, 52000, 84000][slot - 1],
                mastery=0,
            )
        )


def attempt(row, m, task):
    p = m.life
    level = p.get("level", 0)
    if p["injury"] or p["fatigue"] >= 80:
        p["fatigue"] = max(0, p["fatigue"] - 55)
        if p["injury"]:
            paid = p["funds"] >= 2
            p["funds"] -= 2 * paid
            p["injury"] = max(0, p["injury"] - 1 - int(paid))
            return "求医养伤" if paid else "休养等候药材"
        return "休整恢复"
    hunt = level and level < 99 and level % 10 == 0 and p["rings"] < level // 10
    job = p["funds"] < (6 if hunt else 1)
    stat = "魅力" if job else "体魄" if hunt else p["style"]
    mod = (p["attributes"][stat] - 10) // 2
    bonuses = {"资质": mod, "积累": min(4, p.get("setbacks", 0)), "疲劳": -(p["fatigue"] // 40)}
    if hunt:
        bonuses["魂技"] = max((s["mastery"] for s in p["skills"]), default=0) // 30
    trial = dice.roll(stat, 14 if hunt else 12, bonuses)
    p["trial"] = trial
    ok = trial["grade"] >= 3
    p["effort"] = p.get("effort", 0) + 1
    p["setbacks"] = 0 if ok else p.get("setbacks", 0) + 1
    p["fatigue"] += 16 if hunt else 10
    if job:
        p["funds"] += 6 if ok else 2
        return "帮工筹措生活费"
    if hunt:
        p["funds"] -= 6
        if ok:
            p["rings"] += 1
            profile(row, p)
            return f"猎魂成功，习得{p['skills'][-1]['name']}"
        if trial["grade"] <= 1:
            p["injury"] = 3
        return "猎魂受伤" if p["injury"] else "猎魂失手，重新寻踪"
    p["funds"] = min(200, p["funds"] - 1 + int(ok) * 3)
    fact = task[:65] + (" · 有所进展" if ok else " · 受挫后调整计划")
    if ok and level and level < 99:
        if p["skills"]:
            s = p["skills"][p["effort"] % len(p["skills"])]
            s["mastery"] = min(100, s["mastery"] + 3)
        p["xp"] = p.get("xp", 0) + round((24 + p["talent"] / 3) / (1 + level / 55))
        if p["xp"] >= 100:
            p["level"] += 1
            p["xp"] -= 100
            fact += f"，修炼至{p['level']}级"
            if p["level"] % 5 == 0:
                p["attributes"][stat] = min(20, p["attributes"][stat] + 1)
    return fact


def develop(row, mind, days, turn, date):
    from app.services.npc_mind import Insight
    from app.services.world_clock import ordinal, label

    if days <= 0 or row["life_status"] != "alive" or (not row["known_by_player"] and not mind.steps):
        return
    p = mind.life
    profile(row, p)
    from app.services.decisions import choose, career

    choose(row, p)
    if not mind.goal:
        mind.goal = "精进修为" if p.get("level") else "积攒旅费"
    start = (ordinal(date) or days + 1) - days
    p.setdefault("since", start)
    offset = 15 - p.get("days", 0) % 15
    p["days"] = (p.get("days", 0) + days) % 15
    # Existing archives can have up to 89 days on the old tier clock.
    for n in range(max(1, offset), days + 1, 15):
        deadline = 0
        task = mind.goal
        for step in mind.steps:
            deadline += step.days
            if mind.elapsed + n <= deadline:
                task = step.activity
                break
        p["period"] = p.get("period", 0) + 1
        from app.services.legacy import learn

        if p.get("request"):
            fact = "等候援助"
        elif p.get("study") and not p["injury"]:
            fact = learn(p)
        elif p["period"] % 7 == 0 and not p["injury"] and mind.elapsed + n > deadline:
            fact = career(p)
        else:
            fact = attempt(row, mind, task)
        p["last"] = fact
        mind.remember(
            Insight(kind="witnessed", fact=fact, source="个人经历", turn=turn, date=label(start + n))
        )
        for x in [k for k in mind.knowledge if k.source == "个人经历"][6:]:
            mind.knowledge.remove(x)


def observation(m):
    p = m.life
    return dict(
        level=p.get("level"),
        rings=p.get("rings"),
        condition="养伤" if p.get("injury") else "疲惫" if p.get("fatigue", 0) >= 70 else "正常",
    )


def revealed_power(row, mind):
    """Apply earned levels to an existing public level only upon meeting again."""
    level = mind.life.get("level", 0)

    def advance(match):
        return str(level) if int(match[0]) < level <= 99 else match[0]

    return re.sub(r"(?<!\d)\d{1,3}(?=\s*级)", advance, row["power_desc"], count=1)

"""Local chapters have separate reputations, resources and public projects."""

import re
from fastapi import HTTPException
from app.services.world_clock import advance
from app.services.dice import roll
from app.services.attributes import sheet, difficulty

GROUPS = {
    "学院": ("悟性", "助教", "院内导师", ["协助新生入学", "编写魂兽图鉴", "筹备学院大赛"]),
    "商会": ("魅力", "行商", "分会理事", ["核对药价", "协商新商路", "筹建驿站"]),
    "猎魂团": ("体魄", "队员", "领队", ["勘察林地", "护送学员", "建立救援营地"]),
}


def region(location):
    match = re.match(r"^(.{1,16}?[城村镇])", location)
    return match[1] if match else location[:24] or "当地"


def entries(d, place):
    town = region(place)
    for name, (stat, junior, senior, work) in GROUPS.items():
        item = d.get("groups", {}).get(town + "·" + name, {})
        rep = item.get("rep", 0)
        rank = senior if rep >= 24 else junior if rep >= 8 else "见习" if rep > 0 else "未加入"
        stage = item.get("stage", 0)
        yield dict(
            name=name,
            town=town,
            rep=rep,
            rank=rank,
            stat=stat,
            task=work[stage % 3],
            disrupted=town in d.get("relief", {}),
            funds=item.get("funds", 12),
            progress=item.get("progress", 0),
            stage=stage,
            action="【差事】" + town + "·" + name + "｜" + work[stage % 3],
        )


def serve(action, d, state):
    ds = state.character.douluo_state
    entry = next((e for e in entries(d, state.save.current_location) if e["action"] == action), None)
    if not entry or ds.growth.fatigue >= 90 or ds.growth.duel:
        raise HTTPException(409, "差事已变化或当前无法出勤，请休整并刷新")
    stat = entry["stat"]
    r = roll(
        stat,
        12,
        {"属性": sheet(state)[stat]["bonus"], "难度": difficulty(state), "资历": int(entry["rep"] >= 8)},
    )
    return outcome(r, entry, state)


def outcome(r, entry, state):
    ok = r["grade"] >= 3
    pay = min(entry["funds"], (5 if entry["rep"] >= 24 else 3) if ok else 0)
    if entry.get("disrupted"):
        pay //= 2
    change = (-3, -1, 1, 4, 6, 8)[r["grade"]]
    r.update(
        kind="service",
        entry=entry,
        cost=-pay,
        reputation=change,
        fatigue=10 if r["grade"] == 2 else 6,
        date=advance(state.save.current_date, 2),
        note=f"{entry['town']} · {entry['name']} 声望 {change:+} · 报酬 {pay}",
    )
    return r


def commit(d, r):
    e = r["entry"]
    key = e["town"] + "·" + e["name"]
    group = d.setdefault("groups", {}).setdefault(key, dict(rep=0, stage=0, progress=0, funds=12))
    group["rep"] = max(-30, min(60, group["rep"] + r["reputation"]))
    group["funds"] += r["cost"]
    group["progress"] += max(0, r["reputation"]) * 3


def advance_groups(d, days, date):
    for key, g in d.get("groups", {}).items():
        n, g["days"] = divmod(g.get("days", 0) + days, 7)
        for i in range(n):
            g["funds"] = min(60, g["funds"] + 4)
            g["weeks"] = g.get("weeks", 0) + 1
            if not g["weeks"] % 3 and g["funds"] >= 26:
                g["funds"] -= 6
                g["progress"] += 7
        g["progress"] += n * 3
        while g["progress"] >= 100:
            g["progress"] -= 100
            name = key.rsplit("·", 1)[-1]
            done = GROUPS[name][-1][g["stage"] % 3]
            g["stage"] += 1
            d.setdefault("civic", []).append(dict(date=date, text=key + " 完成「" + done + "」"))
            d["civic"] = d["civic"][-30:]

"""Enrollment, time-limited examinations and contests over shared regional funding."""

from fastapi import HTTPException
from app.services.society import region
from app.services.world_clock import advance, label, ordinal
from app.services.attributes import sheet
from app.services import dice


def menu(d, place):
    town = region(place)
    s = d.get("school")
    actions = []
    if not s:
        actions.append("申请入学")
    elif town == s["town"] and not s.get("graduate"):
        actions += ["研习理论", "参加实训"]
        if s["study"] >= 6 and not s.get("monitor"):
            actions.append("竞选班长")
        if s.get("monitor"):
            actions.append("组织互助课")
    for key, g in d.get("groups", {}).items():
        if key.startswith(town + "·") and g["rep"] >= 8 and g["funds"] >= 8:
            actions.append("争取拨款·" + key.split("·")[-1])
    return ["【学务】｜" + a for a in actions]


def perform(action, d, state):
    place = state.save.current_location
    date = state.save.current_date
    if (
        action not in menu(d, place)
        or not advance(date, 1)
        or state.character.douluo_state.growth.fatigue >= 85
    ):
        raise HTTPException(409, "请先休整，或确认当前所在地和身份")
    a = action.split("｜")[-1]
    s = d.get("school", {})
    exam = a == "竞选班长"
    winner = (
        not exam
        or dice.roll("魅力", 12, {"学分": min(6, s["study"] // 2), "人缘": sheet(state)["魅力"]["bonus"]})[
            "grade"
        ]
        >= 3
    )
    return dict(
        kind="school",
        grade=3 if winner else 1,
        hidden=False,
        note=a + (" · 当选" if exam and winner else " · 落选" if exam else ""),
        campus=region(place),
        task=a,
        date=advance(date, 2),
        gain=3 if a in ["研习理论", "参加实训"] else 0,
        fatigue=8,
        focus={"研习理论": "悟性", "参加实训": "体魄"}.get(a),
        days=2,
    )


def schedule(d, day):
    from app.services.incidents import create

    s = d["school"]
    e = create(
        d,
        day + 30,
        "期末考",
        s["town"],
        priority=3,
        span=5,
        school=True,
        description=f"第{s['term']}学期，至少 6 学分方能通过。班长组织互助课可抵实训。",
    )
    s["exam"] = label(e["day"])


def commit(c, sid, d, r, date, place):
    town = region(place)
    a = r.get("task", "")
    if r.get("kind") == "school":
        if a == "申请入学":
            peers = [
                x[0]
                for x in c.execute(
                    "SELECT name FROM npcs WHERE save_id=? AND known_by_player=1 AND life_status='alive' AND current_location=? ORDER BY affinity DESC,id LIMIT 4",
                    (sid, place),
                )
            ]
            d["school"] = dict(town=town, term=1, study=0, monitor=False, peers=peers, failures=0)
            schedule(d, ordinal(r["date"]))
        elif a.startswith("争取拨款"):
            key = town + "·" + a.split("·")[-1]
            g = d["groups"][key]
            g["funds"] -= 8
            g["progress"] += 32
            g["rep"] = min(60, g["rep"] + 2)
            for k, v in d["groups"].items():
                if k != key and k.startswith(town + "·"):
                    v["rep"] = max(-30, v["rep"] - 2)
            d["civic"] = (d.get("civic", []) + [dict(date=date, text=key + "获拨款，其他组织不满")])[-30:]
        elif a == "竞选班长":
            d["school"]["monitor"] = r["grade"] >= 3
        else:
            d["school"]["study"] += 3 if a != "组织互助课" else 5
            if a == "组织互助课":
                for peer in d["school"]["peers"]:
                    c.execute(
                        "UPDATE npcs SET affinity=min(100,affinity+1) WHERE save_id=? AND name=? AND current_location=? AND life_status='alive'",
                        (sid, peer, place),
                    )
    s = d.get("school")
    if s and s["town"] == town and not s.get("graduate") and r.get("kind") == "routine":
        credits, s["practice_days"] = divmod(s.get("practice_days", 0) + r["counts"]["体"], 2)
        s["study"] += r["counts"]["课"] + credits


def finish(d, e, day, result, choice):
    from app.services.incidents import record

    s = d["school"]
    passed = result == "成功" and s["study"] >= 6
    if passed:
        s["term"] += 1
    else:
        s["failures"] += 1
    text = "升入下一学期" if passed else "学分不足或缺考，留级重修"
    if s["term"] > 3:
        s.update(graduate=True, term=3, exam="已毕业")
        g = d.setdefault("groups", {}).setdefault(
            e["town"] + "·学院", dict(rep=0, stage=0, progress=0, funds=12)
        )
        g["rep"] = max(8, g["rep"])
        text = "毕业，取得助教资格"
    else:
        schedule(d, day)
    s.update(study=0, practice_days=0, monitor=False)
    record(d, e, day, "通过" if passed else "未通过", choice, text)

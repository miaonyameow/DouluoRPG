"""Personal ambitions, budgets and help requests. Each consequence belongs to one saved decision."""

from app.services.lives import options
from app.services.npc_mind import read_mind, persist, Insight
from app.services.bonds import adjust
from app.services.world_clock import label
from app.services.society import region
from app.services import dice

PATHS = {
    "学院": ("拜师进修", "助教", "悟性"),
    "商会": ("开设药铺", "掌柜", "魅力"),
    "猎魂团": ("加入护卫队", "向导", "体魄"),
}


def choose(row, p):
    if "ambition" in p:
        return
    traits = row["personality_anchor"] if "personality_anchor" in row.keys() else ""
    path = (
        "商会"
        if "谨慎" in traits
        else "猎魂团"
        if "好胜" in traits
        else {"力量": "猎魂团", "体魄": "猎魂团", "魅力": "商会", "敏捷": "商会"}.get(p["style"], "学院")
    )
    p.update(
        path=path,
        ambition=PATHS[path][0],
        career="学徒",
        proud=any(x in traits for x in ["要强", "自尊", "骄傲"]),
        plans=0,
    )


def career(p):
    if p.get("request"):
        return "等待答复，暂缓远行"
    if p["career"] != "学徒":
        p["funds"] = min(200, p["funds"] + 4)
        return p["career"] + "当值，领取报酬"
    if p["funds"] < 15:
        p["funds"] += 3
        return "为" + p["ambition"] + "打零工，积蓄增加"
    p["funds"] -= 10
    p["plans"] += 1
    _, title, stat = PATHS[p["path"]]
    r = dice.roll(stat, 13, {"专长": (p["attributes"][stat] - 10) // 2, "经验": min(4, p["plans"])})
    p["career_roll"] = r
    if r["grade"] >= 3:
        p.update(career=title, ambition="培养后辈")
        p["attributes"][stat] += 1
        return "通过考核，成为" + title
    if p["plans"] >= 2:
        p["path"] = "商会" if p["path"] != "商会" else "学院"
        p.update(plans=0, ambition=PATHS[p["path"]][0])
        return "屡次受挫，转而决定" + p["ambition"]
    return "考核落选，重新筹措学费"


def opportunities(c, sid, d, today, days):
    from app.services.incidents import create

    if not days or not options(d)["自主成长"] or today < d.get("next_help", 0):
        return
    candidates = []
    for row in c.execute(
        "SELECT * FROM npcs WHERE save_id=? AND known_by_player=1 AND life_status='alive' ORDER BY affinity DESC,id",
        (sid,),
    ):
        m = read_mind(row)
        p = m.life
        if not p.get("ambition") or p.get("request") or today < p.get("cooldown", 0):
            continue
        injured = p.get("injury", 0) >= 2
        if not injured and (p["career"] != "学徒" or today - p.get("since",today-days) < 75 or p["funds"] >= 15):
            continue
        if options(d)["多维关系"] and m.bond.get("信任", 0) < -6:
            continue
        candidates.append((injured, row, m))
    if candidates:
        danger, row, m = max(candidates, key=lambda v: v[0])
        p = m.life
        name = row["name"]
        kind = "猎魂遇险" if danger else "人生抉择"
        story = "猎魂失手，急需药师救治" if danger else "想要" + p["ambition"] + "，但手头拮据"
        e = create(
            d,
            today,
            kind,
            region(row["current_location"]),
            priority=4 if danger else 2,
            span=5 if danger else 14,
            person=name,
            description=name + " · " + story + ("。不愿接受施舍。" if p["proud"] else "。"),
            proud=p["proud"],
        )
        p["request"] = e["id"]
        persist(c, row, m)
        d["next_help"] = today + 30


def apply(c, sid, d, turn):
    for e, day, ok, choice in d.pop("personal_effects", []):
        row = c.execute("SELECT * FROM npcs WHERE save_id=? AND name=?", (sid, e["person"])).fetchone()
        if not row:
            continue
        m = read_mind(row)
        p = m.life
        p.pop("request", None)
        p["cooldown"] = day + 180
        text = "已故，未能赴约"
        if row["life_status"] == "alive":
            if e["kind"] == "猎魂遇险":
                if ok:
                    p.update(injury=0, fatigue=15)
                    text = "获救，决定休整后重新猎魂"
                else:
                    roll = dice.roll("体魄", 14, {"体质": (p["attributes"]["体魄"] - 10) // 2})
                    p["survival"] = roll
                    if options(d)["允许死亡"] and roll["grade"] == 0:
                        text = "猎魂重伤，救援未至，伤重离世"
                        c.execute(
                            "UPDATE npcs SET life_status='dead',notes=notes||? WHERE id=?",
                            (" " + label(day) + text, row["id"]),
                        )
                    else:
                        p["injury"] = 4
                        p["attributes"]["体魄"] = max(6, p["attributes"]["体魄"] - 1)
                        text = "独自脱险，落下旧伤"
            elif ok:
                p["funds"] = max(15, p["funds"] + 3)
                text = "获得工读机会，" + career(p)
            else:
                p.update(career="行脚商", ambition="自筹旅费", path="商会")
                text = "放弃原计划，改做行脚商"
            if ok and options(d)["多维关系"]:
                adjust(m, {"信任": 6, "恩怨": 6})
            m.remember(Insight(kind="witnessed", fact=text, source="人生转折", date=label(day), turn=turn))
        p["last"] = text
        persist(c, row, m)
        for item in d.get("past", []):
            if item["id"] == e["id"]:
                item["text"] = row["name"] + " · " + text

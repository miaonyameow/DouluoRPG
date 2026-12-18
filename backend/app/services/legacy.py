"""History grounded in actual transfers, encounters and defeats."""

from app.services.world_clock import ordinal
from app.services.npc_mind import read_mind, persist
from app.services import dice


def item(d, token, date, event):
    entries = d.setdefault("relics", [])
    record = dict(name=token["name"], origin=token.get("origin", ""), date=date, event=event)
    if not entries or entries[-1] != record:
        entries.append(record)
    d["relics"] = entries[-120:]


def track(d, turn, hero, date):
    before = turn.state.character.categorized_inventory.tokens
    after = hero.categorized_inventory.tokens
    if not d.get("relics"):
        for t in before:
            item(d, t.model_dump(), turn.state.save.current_date, "随身携带")
    for src, dst, event in [(before, after, "离开行囊"), (after, before, "收入行囊")]:
        for token in src:
            if token not in dst:
                item(d, token.model_dump(), date, event)


def meet(row, m, date, scene):
    from app.services.lives import observation

    p = m.life
    old = p.get("seen")
    new = dict(**observation(m), date=date, place=scene, identity=row["identity"])
    if old and old.get("date") and old["date"] != date:
        gap = (ordinal(date) or 0) - (ordinal(old["date"]) or 0)
        if gap >= 90:
            fields = [
                ("place", "地点"),
                ("identity", "身份"),
                ("level", "等级"),
                ("rings", "魂环"),
                ("condition", "状态"),
            ]
            diff = [
                f"{label} {old[k]} → {new[k]}"
                for k, label in fields
                if old.get(k) != new.get(k) and old.get(k) != None
            ]
            p["reunion"] = f"阔别 {gap} 天 · " + ("，".join(diff) or "仍是旧时模样")
    p["seen"] = new


def rival(c, sid, r):
    if not r.get("enemy_name") or r["ended"] != "击退对方":
        return
    row = c.execute(
        "SELECT * FROM npcs WHERE save_id=? AND name=? AND known_by_player=1", (sid, r["enemy_name"])
    ).fetchone()
    if not row:
        return
    m = read_mind(row)
    p = m.life
    p["losses"] = p.get("losses", 0) + 1
    p["study"] = r["mode"]
    p["study_days"] = 0
    persist(c, row, m)


def learn(p):
    p["study_days"] += 15
    if p["study_days"] < 30:
        return "复盘上次落败的经过"
    if p["funds"] < 4:
        p["funds"] += 2
        return "帮工筹措求师所需"
    p["funds"] -= 4
    r = dice.roll("悟性", 13, {"复盘": min(6, p["study_days"] // 15)})
    if r["grade"] < 3:
        return "求师未果，改日再试"
    p["counter"] = p.pop("study")
    return "学会针对" + p["counter"] + "的拆招"

"""The player-facing graph contains only witnessed evidence involving known people."""

from app.services.npc_mind import read_mind
from app.services.world_clock import ordinal

AXES = {
    "信任": ("愿意托付", "心有戒备"),
    "敬重": ("十分敬重", "有所轻视"),
    "畏惧": ("心存畏惧", "相处放松"),
    "利益": ("互利互助", "利益相冲"),
    "恩怨": ("欠你人情", "心有芥蒂"),
}


def adjust(mind, delta):
    for key, value in delta.items():
        if key in AXES and type(value) is int:
            mind.bond[key] = min(100, max(-100, mind.bond.get(key, 0) + max(-8, min(8, value))))


def witness(mind, item, date, turn):
    quote = item["evidence"]
    if item.get("kind") != "witnessed" or any(
        e["turn"] == turn and e["quote"] == quote for e in mind.encounters
    ):
        return
    old = mind.encounters[-1] if mind.encounters else None
    gap = max(0, (ordinal(date) or 0) - (ordinal(old["date"]) or 0)) if old else 0
    delta = item.get("bond")
    if isinstance(delta, dict) and not any(e["turn"] == turn for e in mind.encounters):
        adjust(mind, delta)
    tie = item.get("tie")
    target = tie.get("target") if isinstance(tie, dict) else None
    weight = sum(min(8, abs(x)) for x in delta.values() if type(x) == int) if isinstance(delta, dict) else 0
    if weight >= 5:
        mind.life.setdefault("strong", []).append(dict(quote=quote, weight=weight, date=date))
        mind.life["strong"] = sorted(mind.life["strong"], key=lambda e: -e["weight"])[:5]
    record = dict(turn=turn, date=date, quote=quote, gap=gap)
    if isinstance(target, str) and target and target in quote and isinstance(tie.get("relation"), str):
        record.update(target=target, relation=tie["relation"][:40])
    mind.encounters.append(record)
    mind.encounters = mind.encounters[-12:]


def impressions(mind):
    return [labels[v < 0] for k, labels in AXES.items() if abs(v := mind.bond.get(k, 0)) >= 5]


def people(conn, sid, enabled):
    rows = conn.execute(
        "SELECT * FROM npcs WHERE save_id=? AND known_by_player=1 ORDER BY is_favorite DESC,id", (sid,)
    ).fetchall()
    names = {r["name"] for r in rows}
    result = []
    for row in rows:
        from app.services.chronicle import vignette

        m = read_mind(row)
        links = {k: v for k, v in m.life.get("visible", {}).items() if k in names}
        stance = m.life.get("stance", "观望")
        for e in m.encounters:
            if e.get("target") in names:
                links[e["target"]] = e["relation"]
        result.append(
            dict(
                reunion=m.life.get("reunion", ""),
                losses=m.life.get("losses", 0),
                stance=stance if enabled else "",
                history=m.life.get("shared", [])[::-1] if enabled else [],
                seen=m.life.get("seen"),
                name=row["name"],
                relation=row["relationship"] or "初识",
                mood=(
                    ["相处融洽"] if row["affinity"] > 15 else ["关系紧张"] if row["affinity"] < -15 else []
                )
                + (impressions(m) if enabled else []),
                links=links if enabled else {},
                events=[{k: e[k] for k in ("date", "quote", "turn", "gap")} for e in m.encounters[::-1]]
                if enabled
                else [],
                story=vignette(row["name"], m.encounters[::-1], m) if enabled and m.encounters else [],
                alive=row["life_status"] != "dead",
            )
        )
    return result


def fellowship(conn, sid, d, today, days, place):
    from app.services.lives import options
    from app.services.npc_mind import persist
    from app.services.world_clock import label

    if not days or not options(d)["多维关系"]:
        return
    rounds, d["social_days"] = divmod(d.get("social_days", 0) + days, 30)
    if not rounds:
        return
    groups = {}
    for row in conn.execute(
        "SELECT * FROM npcs WHERE save_id=? AND life_status='alive' AND current_location!='' ORDER BY id",
        (sid,),
    ):
        groups.setdefault(row["current_location"], []).append((row, read_mind(row)))
    for place_name, pairs in groups.items():
        for step in range(rounds):
            day = today - d["social_days"] - 30 * (rounds - step - 1)
            for i, (row, m) in enumerate(pairs):
                if len(pairs) < 2:
                    break
                target, n = pairs[(i + 1 + (day // 90) % (len(pairs) - 1)) % len(pairs)]
                p = m.life
                peer = target["name"]
                edges = p.setdefault("edges", {})
                last = edges.get(peer, 0)
                clash = (
                    m.goal
                    and m.goal == n.goal
                    and p.get("path") == n.life.get("path")
                    and p.get("career") == "学徒"
                )
                if n.life.get("injury") and p.get("funds", 0) >= 4 and last >= 0:
                    p["funds"] -= 2
                    n.life["funds"] = min(200, n.life.get("funds", 0) + 2)
                    reason, delta = "代付药费", 5
                elif clash:
                    reason, delta = "争夺同一个名额", -4
                elif last < 0:
                    reason, delta = "解开误会", 3
                else:
                    reason, delta = "合力完成差事", 4
                value = edges[peer] = max(-30, min(30, last + delta))
                if len(edges) > 16:
                    edges.pop(next(iter(edges)))
                rel = "决裂" if value <= -10 else "竞争" if value < 0 else "挚友" if value >= 10 else "合作"
                if rel == "挚友":
                    p["fatigue"] = max(0, p.get("fatigue", 0) - 5)
                if rel == "决裂":
                    p["fatigue"] = min(100, p.get("fatigue", 0) + 5)
                p["social"] = peer + " · " + reason + " · " + rel
                if place == place_name and row["known_by_player"] and target["known_by_player"]:
                    p.setdefault("visible", {})[peer] = rel
                    p.setdefault("shared", []).append(label(day) + " · " + p["social"])
                    p["shared"] = p["shared"][-6:]
        for row, m in pairs:
            if m.encounters and today - (ordinal(m.encounters[-1]["date"]) or today) > 180:
                for k in ("畏惧", "利益"):
                    v = m.bond.get(k, 0)
                    if v:
                        m.bond[k] = max(0, abs(v) - rounds) * (1 if v > 0 else -1)
            persist(conn, row, m)


def willing(row, m):
    b = m.bond
    if m.life.get("injury", 0) > 0:
        return "伤势未愈"
    if m.life.get("request"):
        return "自身有难"
    if b.get("信任", 0) + b.get("恩怨", 0) < -30:
        return "旧怨未解"
    if b.get("畏惧", 0) > 15 + max(0, b.get("信任", 0)):
        return "心怀畏惧"
    if m.life.get("stance") == "疏远":
        return "你已划清界限"
    rapport = sum(b.get(axis, 0) for axis in ("敬重", "信任", "利益", "恩怨")) // 4
    if row["affinity"] + rapport + (3 if m.life.get("stance") == "信赖" else 0) < 10:
        return "交情尚浅"
    return ""

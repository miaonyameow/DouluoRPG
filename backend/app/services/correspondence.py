"""Messages cross the map in game time. Unsent replies are never returned to clients."""

from fastapi import HTTPException
from app.services.living import enqueue, deliver
from app.services.lives import options
from app.services.npc_mind import Insight, persist, read_mind
from app.services.bonds import adjust
from app.services.world_news import delay
from app.services.world_clock import advance, ordinal


def contact(c, sid, name):
    return c.execute(
        "SELECT * FROM npcs WHERE save_id=? AND name=? AND known_by_player=1", (sid, name)
    ).fetchone()


def command(c, sid, d, body):
    row = c.execute("SELECT * FROM saves WHERE id=?", (sid,)).fetchone()
    today = ordinal(row["current_date"])
    name = str(body.get("name", ""))
    person = contact(c, sid, name)
    if not today or not person or person["life_status"] == "dead":
        raise HTTPException(409, "请检查收信人和当前日期")
    op = body["op"]
    if op == "honor":
        e = next(
            (e for e in d.get("promises", []) if e["id"] == body.get("id") and e["name"] == name), None
        )
        if not e or e["status"] != "待履行":
            raise HTTPException(409, "这项约定已结束")
        if e["day"] > today:
            raise HTTPException(409, "约定日期还没到")
        e["status"] = "已履行"
        d["queue"] = [q for q in d["queue"] if q["id"] != e["id"]]
        m = read_mind(person)
        if options(d)["多维关系"]:
            adjust(m, {"信任": 5, "恩怨": 3})
        m.remember(
            Insight(
                kind="witnessed",
                fact="如约：" + e["text"][:160],
                source="共同约定",
                turn=row["current_turn"],
                date=row["current_date"],
            )
        )
        persist(c, person, m)
        return
    text = str(body.get("text", "")).strip()
    if not 1 <= len(text) <= 240 or len(d["queue"]) >= 60:
        raise HTTPException(422, "请填写 1 至 240 字，等待中的事项最多 60 条")
    days = (
        body.get("days", 7)
        if op == "promise"
        else max(1, delay(row["current_location"], person["current_location"]))
    )
    if type(days) != int or not 1 <= days <= 365:
        raise HTTPException(422, "期限应为 1 至 365 天")
    is_due = op == "promise"
    if not advance(row["current_date"], days):
        raise HTTPException(409, "请先在场景中确定年月")
    if is_due and any(
        e["name"] == name and e["day"] == today + days and e["text"] == text for e in d.get("promises", [])
    ):
        raise HTTPException(409, "这项约定已记录")
    item = enqueue(
        d,
        today + days,
        "约定" if is_due else "寄信",
        text,
        name=name,
        date=advance(row["current_date"], days),
        sent=row["current_date"],
        pause=is_due,
    )
    if not is_due:
        from app.services.postoffice import parcel

        wait = body.get("wait", 0)
        if type(wait) != int or not 0 <= wait <= 365:
            raise HTTPException(422, "寄出延迟为 0 到 365 天")
        item.update(
            day=today + days + wait,
            sent=advance(row["current_date"], wait),
            date=advance(row["current_date"], wait + days),
            gold=body.get("gold", 0),
            token=body.get("token", ""),
        )
        if type(item["gold"]) != int or item["gold"] < 0 or not isinstance(item["token"], str):
            raise HTTPException(422, "附件无效")
        parcel(c, sid, item)
        if item["token"]:
            from app.services.legacy import item as trace

            trace(d, item["token"], row["current_date"], "交付信使，寄给" + name)
        d["queue"].sort(key=lambda x: (x["day"], x["id"]))
    if is_due:
        d.setdefault("promises", []).append(dict(item, status="待履行"))
        d["promises"] = [e for e in d["promises"] if e["status"] == "待履行"] + [
            e for e in d["promises"] if e["status"] != "待履行"
        ][-30:]


def process(c, sid, d, today, date, days, turn):
    policy = options(d)
    for name in d.pop("practice", []):
        friend = contact(c, sid, name)
        if friend:
            m = read_mind(friend)
            if policy["多维关系"]:
                adjust(m, {"敬重": 4, "信任": 3})
            for s in m.life.get("skills", []):
                s["mastery"] = min(100, s["mastery"] + 3)
            persist(c, friend, m)
    for item in deliver(d, today):
        if item["kind"] != "寄信":
            continue
        p = contact(c, sid, item["name"])
        if item.get("token"):
            from app.services.legacy import item as trace

            trace(
                d,
                item["token"],
                item["date"],
                item["name"] + " 收到" if p and p["life_status"] not in ("dead", "missing") else "退回行囊",
            )
        if not p or p["life_status"] in ("dead", "missing"):
            from app.services.postoffice import parcel

            parcel(c, sid, item, True)
            item.pop("suggested", None)
            item["kind"] = "退信"
            continue
        m = read_mind(p)
        m.remember(
            Insight(
                kind="heard",
                fact=item["text"][:180],
                source="主角来信",
                turn=turn,
                date=item["date"] or date,
            )
        )
        from app.services.lives import profile
        from app.services.decisions import choose

        profile(p, m.life)
        choose(p, m.life)
        m.life.setdefault("since", today - days)
        m.life["funds"] = m.life.get("funds", 8) + item.get("gold", 0)
        if item.get("token"):
            m.life.setdefault("tokens", []).append(item["token"])
        persist(c, p, m)
        from app.services.postoffice import reply

        answer = reply(m, item["text"], item.pop("suggested", None), policy["多维关系"])
        wait = item["day"] - ordinal(item["sent"])
        enqueue(
            d, item["day"] + wait, "回信", answer, name=p["name"], date=advance(item["date"] or date, wait)
        )
    deliver(d, today)
    for item in d.get("promises", []):
        if item["status"] == "待履行" and item["day"] < today and not policy["等待主角"]:
            item["status"] = "已失约"
            p = contact(c, sid, item["name"])
            if p and p["life_status"] != "dead":
                m = read_mind(p)
                if policy["多维关系"]:
                    adjust(m, {"信任": -6, "恩怨": -5})
                m.remember(
                    Insight(
                        kind="witnessed",
                        fact="未赴约：" + item["text"][:160],
                        source="共同约定",
                        turn=turn,
                        date=date,
                    )
                )
                persist(c, p, m)
    if days and policy["主动来信"] and today - d.get("last_letter", today - days) >= 30:
        people = c.execute(
            """SELECT * FROM npcs WHERE save_id=? AND known_by_player=1 AND life_status='alive'
                 AND (is_favorite=1 OR affinity>=20) ORDER BY id""",
            (sid,),
        ).fetchall()
        if people:
            i = d.get("letters", 0)
            p = people[i % len(people)]
            m = read_mind(p)
            subject = m.life.get("last") or m.goal or "我有些近况想当面和你聊聊"
            from app.services.incidents import create
            from app.services.society import region

            invite = "有空来陪我演练吗？"
            if not any(e.get("guest") == p["name"] for e in d.get("windows", [])):
                create(
                    d,
                    today,
                    "同伴邀约",
                    region(p["current_location"]),
                    span=10,
                    guest=p["name"],
                    description=p["name"] + " · " + subject + "。" + invite,
                )
            enqueue(d, today, "来信", subject + "。" + invite, name=p["name"], date=date)
            deliver(d, today)
            d.update(last_letter=today, letters=i + 1)
    if days:
        d.setdefault("last_letter", today - days)

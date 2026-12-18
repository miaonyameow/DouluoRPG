"""Durable event windows. Decisions are settled like normal actions, never during a GET."""

from fastapi import HTTPException
from app.services.lives import options
from app.services.world_clock import label, ordinal, advance
from app.services.society import region
from app.services.attributes import sheet

CASES = {
    "断桥": (
        "河水漫过桥墩，商队还在路上。",
        "商会",
        "组织抢修",
        "体魄",
        "桥梁保住，商路恢复",
        "桥断货滞，商会损失经费",
    ),
    "疫草": ("药圃发现病斑，学院急需辨认病株。", "学院", "隔离病株", "悟性", "保住了药圃", "药圃暂时关闭"),
    "兽潮": (
        "林缘足迹密集，猎户担心兽群南下。",
        "猎魂团",
        "引开兽群",
        "敏捷",
        "村民安全撤离",
        "兽群冲破巡逻线",
    ),
}


def create(d, day, kind, town, priority=2, span=7, **kw):
    d["serial"] = d.get("serial", 0) + 1
    e = dict(id=d["serial"], day=day, until=day + span, kind=kind, town=town, priority=priority, **kw)
    d.setdefault("windows", []).append(e)
    return e


def next_day(d, start):
    return d.get("local_next", start + 67)


def deadline(d, start):
    return min(
        [next_day(d, start)]
        + [e["day"] for e in d.get("windows", []) if e["day"] > start and e["priority"] >= 2]
    )


def describe(e):
    if "description" in e:
        return e["description"]
    return CASES[e["kind"]][0]


def choices(e):
    if e.get("follow"):
        return ["提交证据请援" if e.get("verified") else "组织救援", "放弃介入"]
    if e.get("school"):
        return ["参加期末考", "请求延期", "放弃介入"]
    if e.get("guest"):
        return ["一同演练", "放弃介入"]
    if e.get("person"):
        return (
            ["赶去救治" if e["kind"] == "猎魂遇险" else "介绍工读"]
            + ([] if e["proud"] else ["筹款支援（3 金）"])
            + ["放弃介入"]
        )
    return [CASES[e["kind"]][2], "筹款支援（3 金）", "请求延期", "放弃介入"]


def available(d, now):
    return sorted(
        [e for e in d.get("windows", []) if e["day"] <= now],
        key=lambda e: (-e["priority"], e["until"], e["id"]),
    )


def view(d, date):
    return [
        dict(
            id=e["id"],
            title=e["town"] + " · " + e["kind"],
            text=describe(e),
            date=label(e["day"]),
            end="等你决定" if options(d)["等待主角"] else label(e["until"]),
            actions=[
                f"【介入】｜{e['id']}｜{x}"
                for x in choices(e)
                if not (x == "请求延期" and e.get("delayed"))
            ],
        )
        for e in available(d, ordinal(date) or 0)
    ]


def prepare(action, d, state):
    date = state.save.current_date
    now = ordinal(date)
    e = next(
        (e for e in available(d, now or 0) if action in [f"【介入】｜{e['id']}｜{x}" for x in choices(e)]),
        None,
    )
    if not e or not advance(date, 1):
        raise HTTPException(409, "事件已经变化，请刷新世事")
    choice = action.split("｜")[-1]
    if choice == "请求延期" and e.get("delayed"):
        raise HTTPException(409, "只能延期一次")
    pay = 3 if choice.startswith("筹款") else 0
    if pay > state.character.gold_coins:
        raise HTTPException(409, "金魂币不足")
    outcome = "延期" if choice == "请求延期" else "放弃" if choice == "放弃介入" else "成功"
    if not pay and outcome == "成功" and choice != "提交证据请援":
        if e.get("school") and d["school"]["study"] < 6:
            raise HTTPException(409, "至少需要六学分，先上课或延期")
        stat = (
            "悟性"
            if e.get("school") or e.get("follow")
            else "魅力"
            if e.get("person") or e.get("guest")
            else CASES[e["kind"]][3]
        )
        if region(state.save.current_location) != e["town"]:
            raise HTTPException(409, "请返回事发地或选择远程支援")
        if sheet(state)[stat]["bonus"] < 0 or state.character.douluo_state.growth.fatigue >= 80:
            raise HTTPException(409, "先休整或请人帮忙")
    return dict(
        kind="intervention",
        gain=6 if e.get("guest") and outcome == "成功" else 0,
        event_id=e["id"],
        choice=choice,
        decision=outcome,
        cost=pay,
        grade=3,
        hidden=False,
        date=advance(date, 1),
        fatigue=0 if pay or outcome != "成功" or choice == "提交证据请援" else 15,
        note=e["town"] + " · " + e["kind"] + " · " + choice + " · " + outcome,
    )


def resolve(d, e, day, result, choice):
    if result == "延期":
        e.update(until=max(day, e["until"]) + 7, delayed=True)
        return
    d["windows"].remove(e)
    if e.get("school"):
        from app.services.academy import finish

        return finish(d, e, day, result, choice)
    ok = result == "成功"
    from app.services import inquiry

    if e.get("follow"):
        return inquiry.after(d, e, day, ok)
    if e.get("guest"):
        if ok:
            d.setdefault("practice", []).append(e["guest"])
        record(d, e, day, result, choice, e["guest"] + (" · 共同演练，进度 +6" if ok else " · 未能同行"))
        return
    if e.get("person"):
        d.setdefault("personal_effects", []).append((e, day, ok, choice))
        record(d, e, day, result, choice, e["person"])
        return
    kind = e["kind"]
    _, group, _, _, good, bad = CASES[kind]
    key = e["town"] + "·" + group
    g = d.setdefault("groups", {}).setdefault(key, dict(rep=0, stage=0, progress=0, funds=12))
    g["funds"] = max(0, min(60, g["funds"] + (6 if ok else -8)))
    g["rep"] = min(60, g["rep"] + (5 if ok else 0))
    g["progress"] = max(0, g["progress"] + (18 if ok else -20))
    record(d, e, day, result, choice, good if ok else bad)
    inquiry.branch(d, e, day, ok)


def record(d, e, day, result, choice, detail):
    d.setdefault("past", []).append(
        dict(
            id=e["id"],
            title=e["town"] + " · " + e["kind"],
            date=label(day),
            result=result,
            choice=choice,
            text=detail,
            parent=e.get("parent"),
        )
    )
    d["past"] = d["past"][-80:]


def commit(d, r, date):
    e = next((x for x in d.get("windows", []) if x["id"] == r["event_id"]), None)
    if not e:
        raise HTTPException(409, "事件已结束")
    resolve(d, e, ordinal(date), r["decision"], r["choice"])


def progress(d, today, days, place):
    if days <= 0:
        return
    rules = options(d)
    when = next_day(d, today - days)

    def expire(until):
        if rules["等待主角"]:
            return
        while True:
            due = min(
                (e for e in d.get("windows", []) if e["until"] < until),
                key=lambda x: (x["until"], -x["priority"], x["id"]),
                default=None,
            )
            if not due:
                break
            resolve(d, due, due["until"] + 1, "错过", "未介入")

    while when <= today:
        expire(when)
        i = d.get("season_index", 0)
        if not any(e["kind"] in CASES and e["town"] == region(place) for e in d.get("windows", [])):
            create(d, when, list(CASES)[i % len(CASES)], region(place), span=3 if rules["险境频发"] else 7)
        d["season_index"] = i + 1
        when += 60 if rules["险境频发"] else 120
    expire(today)
    d["local_next"] = when

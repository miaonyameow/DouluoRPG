import re, json
from fastapi import HTTPException
from app.services.world_clock import advance, ordinal
from app.services.lives import options


def parcel(c, sid, item, refund=False):
    gold = item.get("gold", 0)
    token = item.get("token")
    if not gold and not token:
        return
    row = c.execute(
        "SELECT gold_coins,categorized_inventory_json FROM characters WHERE save_id=?", (sid,)
    ).fetchone()
    inv = json.loads(row[1])
    if not refund:
        if type(gold) != int or not 0 <= gold <= row[0]:
            raise HTTPException(409, "金魂币不足")
        if token:
            tokens = inv.get("tokens", [])
            obj = next((x for x in tokens if x["name"] == token), None)
            if not obj:
                raise HTTPException(409, "信物已不在行囊")
            tokens.remove(obj)
            item["token"] = obj
    elif token:
        inv.setdefault("tokens", []).append(token)
    c.execute(
        "UPDATE characters SET gold_coins=?,categorized_inventory_json=? WHERE save_id=?",
        (row[0] + (gold if refund else -gold), json.dumps(inv, ensure_ascii=False), sid),
    )


def reply(m, text, suggested, enabled):

    life = m.life
    intro = "展信安。"
    if enabled and m.bond.get("信任", 0) < -4:
        return intro + "上回的事，我还不能释怀。你的请求恕我不能答应。"
    if life.get("injury") and re.search("邀|一同|一起|切磋", text):
        return intro + "我的伤还没好，暂时不能赴约。"
    if life.get("proud") and re.search("无偿|施舍|资助",text) and not suggested:
        return intro+"学费让我自己挣。若是有正经差事，烦你替我引见。"
    if isinstance(suggested, str) and suggested.strip():
        return intro + suggested.strip()[:210]
    answer = life.get("last", "我这边一切照旧")
    if re.search("打算|目标|理想", text):
        answer = "我想" + (life.get("ambition") or m.goal or "走遍大陆")
    elif re.search("钱|资助", text) and life.get("proud"):
        answer = "我想自己挣这笔钱，有合适的差事请告诉我"
    return intro + answer + "。下次见面细说。"


def capture(c, sid, d, turn, patch, hero):
    from app.services.correspondence import command
    from fastapi import HTTPException

    text = turn.user_action or ""
    people = [x.name for x in turn.state.npcs if x.known_by_player and x.name in text]
    date = turn.state.save.current_date
    now = ordinal(date)
    if not now:
        return
    for item in d.get("queue", []):
        if item["kind"] == "寄信":
            replies = patch.event.get("回信")
            if isinstance(replies, dict) and isinstance(replies.get(str(item["id"])), str):
                item["suggested"] = replies[str(item["id"])][:210]
    rings = max([len(s.rings) for s in hero.douluo_state.martial_souls] or [0])
    for e in d.get("promises", []):
        if e["status"] != "待履行":
            continue
        if e.get("rings") and rings >= e["rings"] and not e.get("ready"):
            from app.services.living import enqueue

            e.update(ready=True, day=ordinal(patch.current_date or date) or now, date=patch.current_date or date)
            enqueue(d, e["day"], "约定", e["text"], date=e["date"], name=e["name"])
        if (
            e["day"] <= now
            and e["name"] in people
            and e["name"] in turn.narrative_text
            and re.search("如约|履行|兑现", text)
            and not re.search("没有|没能|无法|放弃", text)
        ):
            if any(
                w in text and w in e["text"] and w in turn.narrative_text
                for w in ["切磋", "入学", "猎魂", "见面", "赴宴", "上课", "比赛"]
            ):
                try:
                    command(c, sid, d, dict(op="honor", name=e["name"], id=e["id"]))
                except HTTPException:
                    pass
    if len(people) != 1 or not re.search("我(?:答应|承诺|保证)|约好|说定|一言为定", text):
        return
    due = re.search(r"(\d{1,3})天后", text)
    target = re.search(r"第([一二三四五六七八九1-9])(?:枚|个)?魂环", text)
    if not (due or target):
        return
    try:
        command(
            c, sid, d, dict(op="promise", name=people[0], days=int(due[1]) if due else 365, text=text[:240])
        )
    except HTTPException:
        return
    if target and not due:
        e = next(x for x in d["promises"] if x["id"] == d["seq"])
        n = target[1]
        e.update(
            day=10**10,
            date="取得第" + n + "魂环时",
            rings=int(n) if n.isdigit() else "一二三四五六七八九".index(n) + 1,
        )
        d["queue"] = [x for x in d["queue"] if x["id"] != e["id"]]

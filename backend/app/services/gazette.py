"""Archive public reports only after delivery. Keep disagreement rather than declaring truth."""

from app.services.living import load, save


def bulletin(item, distance):
    text = item["content"]
    uncertain = item.get("category") == "gossip" or distance >= 3
    if uncertain and len(text) > 48:
        text = text[:48] + "…（转述有缺）"
    return dict(
        title=item["title"][:100],
        text=text[:420],
        origin=item["location"][:80],
        source=item["source"][:90],
        sent=item.get("date", ""),
        date=item["received_date"],
        route=("当地消息" if distance == 0 else "同城转递" if distance == 1 else "异地转述"),
        rating="待核实" if uncertain else "公开通报" if item.get("category") == "headline" else "单方说法",
    )


def publish(c, sid, inbox, place):
    from app.services.world_news import delay

    d = load(c, sid)
    reports = d.setdefault("paper", [])
    for item in inbox:
        report = bulletin(item, delay(item["location"], place))
        if report not in reports:
            reports.append(report)
    d["paper"] = reports[-60:]
    save(c, sid, d)


def edition(data):
    stories = data.get("paper", [])
    return [
        dict(r, disputed=any(s["title"] == r["title"] and s["text"] != r["text"] for s in stories))
        for r in reversed(stories)
    ]

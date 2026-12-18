"""Independent sources are disclosed only after each visit. No hidden answer is sent to a model."""

from fastapi import HTTPException
from app.services.world_clock import advance, label
from app.services.society import region

TRAILS = {
    "断桥": ("桥工说新木太轻", "账簿显示上季拨款被挪用", "桥梁承包人以朽木冒充新料", "临时渡船"),
    "疫草": ("园丁称新苗来自外地", "病叶只出现在同一批苗床", "带病种苗绕过了隔离", "药材短缺"),
    "兽潮": ("伐木人听见连续爆响", "山口发现未燃尽的引线", "盗采者炸山惊扰了兽群", "疏散猎户"),
}


def branch(d, e, day, ok):
    from app.services.incidents import create

    case = dict(id=e["id"], name=e["kind"], town=e["town"], proof=[], date=label(day), averted=ok)
    d.setdefault("cases", []).append(case)
    d["cases"] = d["cases"][-24:]
    if not ok:
        title = TRAILS[e["kind"]][-1]
        create(
            d,
            day + 3,
            title,
            e["town"],
            parent=e["id"],
            follow=True,
            span=9,
            description=f"因{e['kind']}受阻，需要安排{title}。若不介入，地方差事报酬会降低。",
        )


def view(d):
    return [
        dict(
            x,
            action=""
            if len(x["proof"]) >= 2
            else f"【访查】｜{x['id']}｜" + ("核对物证" if x["proof"] else "走访证人"),
        )
        for x in reversed(d.get("cases", []))
    ]


def inspect(action, d, state):
    item = next((x for x in view(d) if x["action"] == action), None)
    date = advance(state.save.current_date, 1)
    if not item or not date or item["town"] != region(state.save.current_location):
        raise HTTPException(409, "请到事发当地刷新线索")
    n = len(item["proof"])
    fact = TRAILS[item["name"]][n]
    return dict(
        kind="inquiry",
        case=item["id"],
        proof=fact,
        date=date,
        grade=3,
        hidden=False,
        note=item["name"] + " · " + fact + ("。查明：" + TRAILS[item["name"]][2] if n else ""),
    )


def verify(d, r):
    item = next(x for x in d["cases"] if x["id"] == r["case"])
    if r["proof"] in item["proof"]:
        return
    item["proof"].append(r["proof"])
    if len(item["proof"]) == 2:
        item["truth"] = TRAILS[item["name"]][2]
        d.setdefault("paper", []).append(
            dict(
                title=item["name"] + "调查",
                text=item["truth"],
                origin=item["town"],
                source="证人与物证",
                sent=item["date"],
                date=r["date"],
                route="实地查证",
                rating="已核实",
            )
        )
        d["paper"] = d["paper"][-60:]
        d.setdefault("relief", {}).pop(item["town"], None)
        for e in d.get("windows", []):
            if e.get("parent") == item["id"]:
                e["verified"] = True


def after(d, e, day, ok):
    from app.services.incidents import record

    if not ok:
        d.setdefault("relief", {})[e["town"]] = e["id"]
    else:
        d.setdefault("relief", {}).pop(e["town"], None)
    record(
        d,
        e,
        day,
        "恢复" if ok else "受阻",
        "安排救援" if ok else "未介入",
        "地方秩序恢复" if ok else "差事报酬减少，查清原委可解除",
    )

"""A compact player-visible receipt, captured at settlement, before background simulation."""
from collections import Counter

from app.schemas.game import SaveFullStateResponse


def inventory(character):
    counts = Counter()
    for category in character.categorized_inventory.model_dump().values():
        for item in category:
            counts[item["name"]] += item.get("quantity", 1)
    return counts


def journal(before: SaveFullStateResponse, after: SaveFullStateResponse) -> list[str]:
    old, new = before.character, after.character
    a, b = old.douluo_state, new.douluo_state
    changes = []

    def diff(kind, field, x, y, unit=""):
        if x != y and x is not None and y is not None:
            changes.append(f"{kind} · {field} {x}{unit} → {y}{unit}")

    if new.enable_douluo:
        diff("成长", "等级", a.soul_power, b.soul_power)
        diff("成长", "修炼", a.cultivation_progress, b.cultivation_progress, "%")
        diff("成长", "暂存修为", a.overflow_progress, b.overflow_progress, "%")
        diff("成长", "剩余魂力", a.current_mp, b.current_mp)
        diff("成长", "魂环", sum(len(s.rings) for s in a.martial_souls),
             sum(len(s.rings) for s in b.martial_souls))
        if a.is_bottleneck != b.is_bottleneck:
            changes.append("成长 · " + ("抵达瓶颈" if b.is_bottleneck else "突破瓶颈"))
    diff("行囊", "金魂币", old.gold_coins, new.gold_coins)
    counts = inventory(new)
    counts.subtract(inventory(old))
    for name, delta in counts.items():
        if delta:
            changes.append(f"行囊 · {name} {delta:+d}")
    # Only reveal relationships the player already knows. Never copy internal notes or thoughts.
    known = {npc.id: npc for npc in before.npcs if npc.known_by_player}
    for npc in after.npcs:
        if not npc.known_by_player:
            continue
        previous = known.get(npc.id)
        if previous is None:
            changes.append("人物 · 结识" + npc.name)
        elif previous.relationship != npc.relationship:
            diff("人物", npc.name, previous.relationship or "初识", npc.relationship or "初识")
        elif previous.affinity != npc.affinity:
            changes.append("人物 · " + npc.name + ("对你更亲近了" if npc.affinity > previous.affinity else "对你疏远了"))
    diff("行程", "地点", before.save.current_location, after.save.current_location)
    diff("行程", "日期", before.save.current_date, after.save.current_date)
    quests = {q.title: q.progress for q in before.save.quests}
    for q in after.save.quests:
        if q.title not in quests:
            changes.append("任务 · 新增「" + q.title + "」")
        elif quests[q.title] != q.progress:
            changes.append("任务 · 「" + q.title + "」有进展")
        quests.pop(q.title, None)
    changes.extend("任务 · 移出「" + title + "」" for title in quests)
    return changes

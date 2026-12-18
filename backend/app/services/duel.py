"""Short exchanges use guard rather than lethal damage. Narration supplies the choreography."""

import re

from app.services import dice
from app.services.attributes import pressure
from app.services.growth import attempt, card
from app.services.techniques import techniques


def tactics(state):
    ds = state.character.douluo_state
    g = ds.growth
    if not g.duel:
        opponents = {"同阶陪练": ds.soul_power, "越阶陪练": min(100, ds.soul_power + 10)}
        for npc in state.npcs:
            if (
                npc.known_by_player
                and npc.current_location
                and npc.current_location == state.save.current_location
                and npc.life_status not in ("dead", "missing", "死亡", "已故")
            ):
                level = re.search(r"(\d{1,3})\s*级", npc.power_desc)
                if level:
                    opponents[npc.name] = min(100, int(level[1]))
        for name, level in opponents.items():
            yield card(
                "切磋",
                f"切磋 · {name} Lv.{level}",
                "双方各 12 架势 · 破防分胜负 · 随时退出",
                kind="duel",
                start={"name": name, "level": level, "ally": 12, "foe": 12, "edge": 0},
                disabled=g.fatigue >= 90,
            )
        return
    d = g.duel
    status = f"{d['name']} · 我方 {d['ally']} / 敌方 {d['foe']} · "
    yield card("交锋", "结束切磋", status + "收手并恢复自由行动", kind="duel", stop=True)
    moves = [("正面进攻", "力量", 13, 6, 0), ("诱敌反击", "敏捷", 13, 4, 0), ("精神牵制", "精神", 14, 4, 0)]
    cost = max(5, (ds.max_mp or 0) // 10)
    moves.extend(("施展 · " + name, "精神", 13, 10, cost) for name in techniques(ds))
    for title, stat, dc, sides, mp in moves:
        skill = title.removeprefix("施展 · ") if mp else ""
        yield attempt(
            state,
            "交锋",
            title,
            status + f"D{sides}+2 · 消耗 {mp} MP" + (" · 成功可获一次优势，不连锁" if sides == 4 else ""),
            stat,
            dc,
            d["edge"],
            kind="duel",
            sides=sides,
            mp=-mp,
            skill=skill,
            disabled=(ds.current_mp or 0) < mp,
            bonuses={"熟练": g.mastery.get(skill, 0) // 25, "境界差": pressure(ds.soul_power, d["level"])},
        )


def exchange(r, state):
    if r.get("start") or r.get("stop"):
        r.update(next_duel=r.get("start", {}), note=r["title"])
        return r
    d = dict(state.character.douluo_state.growth.duel)
    level = r["grade"]
    hit = dice.die(r["sides"]) + 2 + max(0, level - 3) if level >= 2 else 0
    taken = dice.die(6) + (2 if level < 2 else 0) if level <= 2 else 0
    d["foe"] = max(0, d["foe"] - hit)
    d["ally"] = max(0, d["ally"] - taken)
    d["edge"] = -1 if level == 0 else int(level >= 3 and r["sides"] == 4 and r["edge"] != 1)
    ended = not min(d["ally"], d["foe"])
    won = ended and d["ally"] > 0
    outcome = ("获胜" if won else "平局" if d["ally"] == d["foe"] else "落败") if ended else "继续交锋"
    r.update(
        next_duel={} if ended else d,
        won=won,
        gain=4 if won else 0,
        fatigue=3,
        note=f"{outcome} · 我方架势 {d['ally']}（-{taken}）· 敌方 {d['foe']}（-{hit}）",
    )
    return r

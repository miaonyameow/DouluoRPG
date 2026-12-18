"""Per-exchange positions and independent actions for known, consenting allies."""

from copy import deepcopy
from app.services import dice
from app.services.npc_mind import read_mind, persist


def deploy(previous, state, action, allies):
    units = deepcopy(previous.get("units", {}))
    targets = deepcopy(previous.get("targets", {}))
    for n in state.npcs:
        if (
            not n.known_by_player
            or n.life_status != "alive"
            or n.current_location != state.save.current_location
        ):
            continue
        if n.name in action:
            if n.name in allies and len(units) < 3:
                units.setdefault(n.name, dict(guard=9, mp=6))
            elif n.name not in allies and not previous and len(targets) < 3:
                targets[n.name] = 16
    return {k: v for k, v in units.items() if k in allies}, targets


def exchange(d, mode, grade, action, units, targets, name, hit):
    reports = []
    for ally, u in units.items():
        if not u["guard"]:
            continue
        role = "掩护" if mode == "掩护" or d["guard"] < 7 else "控场" if d["range"] == "远" else "追击"
        spell = u["mp"] >= 2
        u["mp"] -= 2 * spell
        roll = dice.roll("精神", 13, {"魂技": 2 * spell})
        if roll["grade"] >= 3:
            if role == "掩护":
                d["guard"] = min(15, d["guard"] + 2)
            elif role == "控场":
                d["edge"] = 1
            else:
                hit += 2
        elif roll["grade"] < 2:
            u["guard"] = max(0, u["guard"] - dice.die(6))
        u["last"] = role + " · " + roll["outcome"]
        reports.append(ally + " " + u["last"])
    if targets:
        targets[name] = max(0, targets[name] - hit)
        live = sum(v > 0 for v in targets.values())
        if live > 1:
            d["guard"] = max(0, d["guard"] - (live - 1))
        d["enemy"] = sum(targets.values())
    else:
        d["enemy"] = max(0, d["enemy"] - hit)
    d.update(units=units, targets=targets)
    return reports


def aftermath(c, sid, r):
    for name, u in r.get("allies", {}).items():
        row = c.execute("SELECT * FROM npcs WHERE save_id=? AND name=?", (sid, name)).fetchone()
        if not row:
            continue
        m = read_mind(row)
        m.life["fatigue"] = min(100, m.life.get("fatigue", 0) + 4)
        if not u["guard"]:
            m.life.update(injury=2, last="协同作战时负伤，暂时无法出战")
        persist(c, row, m)

"""Notable player-visible consequences. Never expose director truth or pending events."""

from app.services.world_clock import ordinal


def capture(data, turn, hero, patch):
    before = turn.state.character.douluo_state
    after = hero.douluo_state
    r = turn.result
    changes = []
    if before.soul_power // 10 != after.soul_power // 10:
        changes.append(f"踏入 {after.soul_power} 级")
    for i, m in enumerate(after.martial_souls):
        old = before.martial_souls[i] if i < len(before.martial_souls) else None
        if old and len(old.rings) < len(m.rings):
            changes.append(f"{m.name} · 第 {len(m.rings)} 环 · {m.rings[-1].skill_name}")
    if r.get("kind") == "research" and r.get("progress") == 100:
        changes.append("自创魂技 · " + r["skill"])
    if r.get("ended"):
        changes.append(r["ended"])
    if r.get("kind") == "service":
        changes.append(r["note"])
    if r.get("mutation") or r.get("bone"):
        changes.append(r["note"])
    if patch.major_intervention_flag:
        changes.append("改变世界走向")
    if not turn.state.save.current_turn or turn.turn_index == 1:
        changes.insert(0, "启程")
    if changes:
        data.setdefault("milestones", []).append(
            dict(
                turn=turn.turn_index,
                date=patch.current_date or turn.state.save.current_date,
                text=" · ".join(changes)[:250],
                choice=turn.user_action[:150] or "冒险开篇",
            )
        )
        data["milestones"] = data["milestones"][-120:]


def portrait(data):
    marks = data.get("milestones", [])
    return dict(
        events=[f"{e['date']} · {e['title']} · {e['choice']} → {e['text']}" for e in data.get("past",[])[-12:]],
        moments=[e["text"] for e in marks[-3:]],
        affiliations=[k for k, v in data.get("groups", {}).items() if v["rep"] >= 8][:6],
        honored=sum(p["status"] == "已履行" for p in data.get("promises", [])),
    )


def vignette(name, events,mind=None):
    """A scene in first person, composed only from known quotes and dates."""
    if not events:
        return ""
    first = events[-1]
    latest = events[0]
    lines = [
        f"《{name}的旧笺》",
        f"我记得{first['date']}。那天的事，我在纸上只留了一行。",
        f"「{first['quote']}」",
    ]
    if latest != first:
        days = max(0, (ordinal(latest["date"]) or 0) - (ordinal(first["date"]) or 0))
        lines += [f"翻过{days}天的日历，我又添了一笔。", f"「{latest['quote']}」"]
    lines.append(
        "旁人会怎样讲这段旧事，我不知道。这两页，我想自己留着。"
        if latest != first
        else "再往下，纸上还是空的。"
    )
    if mind:
        if mind.life.get("reunion"):lines.insert(-1,mind.life["reunion"])
        if mind.life.get("losses"):lines.insert(1,"我数过，自己在这个人手下败过"+str(mind.life["losses"])+"次。")
        if mind.bond.get("信任",0)<-4:lines[-1]="那件事我还记着。下次碰面，我得留一手。"
        elif mind.bond.get("恩怨",0)>4:lines[-1]="这份人情，终有一天我要还。"
        elif mind.bond.get("敬重",0)>4:lines[-1]="总有一天，我也要做到。"
    return lines

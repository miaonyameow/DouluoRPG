"""One check per exchange. Combat scenes can be resolved by rescue or escape."""

import re
from fastapi import HTTPException
from app.services import dice
from app.services.attributes import difficulty, pressure, sheet
from app.services.techniques import techniques

BATTLE = re.compile("正在交战|战斗中|遭到围攻|刀剑相向|战斗尚未结束|陷入战斗|双方对峙|战斗持续")
DANGER = re.compile("潜入|敌营|戒备|警戒|谈判桌|被跟踪|追兵|守卫|暗哨|悬崖|失火|审讯|劫持")
INTENT = re.compile(
    "调包|偷换|换成|悄悄|趁.*不|避开|掩护|救出|救援|撤退|挡住|下毒|威逼|反扑|蒙混|藏进|查证|伺机|伪造|混入|劫走|偷走|翻墙|声东击西|绕开|扑向|骗过|攀上|夺回|换掉|伏击"
)
OPEN = re.compile("发起战斗|拔剑冲向|主动迎战|迎战敌人|开战|掩护.*撤离|冲入敌阵|发起进攻")


def risky(action, scene):
    from app.services.checks import RISK

    action = re.sub(r"《[^》]*》|(?:校服|常服|衣服|外套|制服)换成(?:校服|常服|衣服|外套|制服)", "", action)
    if re.search(
        "调换|对调|顺走|伸.*(?:钱袋|口袋)|摸走|藏匿|冒充|掉包|潜入|溜进|撬开|翻过.*墙|收买|套话|窃听|嫁祸|行贿|蒙汗药|盗取",
        action,
    ):
        return True
    return bool(
        RISK.search(action) or INTENT.search(action) or DANGER.search(scene) or BATTLE.search(scene)
    )


def active(action, state, life):
    if not state.character.enable_douluo or state.character.douluo_state.growth.duel:
        return False
    return bool(
        life.get("battle")
        or OPEN.search(action)
        or (BATTLE.search(state.save.scene_summary) and not life.get("ended"))
    )


def fight(action, state, previous, aid=None, counters=None):
    ds = state.character.douluo_state
    allies = [
        n.name
        for n in state.npcs
        if n.known_by_player
        and n.life_status == "alive"
        and n.current_location
        and n.current_location == state.save.current_location
        and (not aid[n.name] if aid and n.name in aid else n.affinity >= 10)
    ]
    from app.services.skirmish import deploy, exchange

    # A trusted peer can be explicitly named as an opponent.
    allies = [a for a in allies if a not in previous.get("targets", {}) and not any(k + a in action for k in ("迎战", "攻击", "挑战", "对战"))]
    units, targets = deploy(previous, state, action, allies)
    team = next((k for k, v in units.items() if v["guard"]), None)
    refusal = next(
        (
            name + "拒绝协同 · " + why
            for name, why in (aid or {}).items()
            if why
            and name in action
            and name not in allies
            and any(k in action for k in ["协同", "联手", "一起"])
            and (not team or name + "协同" in action)
        ),
        None,
    )
    if refusal:
        raise HTTPException(409, refusal)
    skill = next((name for name in techniques(ds) if name in action), None)
    cost = max(4, (ds.max_mp or 0) // 10) if skill else 0
    if (ds.current_mp or 0) < cost:
        raise HTTPException(409, "魂力不足，改用其他战术。")
    cover = bool(re.search("掩护|救援|救出|护住|挡住", action))
    flee = bool(re.search("撤退|逃离|脱离|突围|撤出", action)) and not cover
    mode = (
        "脱离"
        if flee
        else "掩护"
        if cover
        else "控场"
        if re.search("牵制|佯攻|诱敌|围困", action)
        else "进攻"
    )
    stat = {"脱离": "敏捷", "掩护": "体魄", "控场": "精神", "进攻": "力量"}[mode]
    foe = next(
        (
            n
            for n in state.npcs
            if n.known_by_player
            and n.name in action
            and n.name not in allies
            and n.current_location == state.save.current_location
            and n.life_status == "alive"
        ),
        None,
    )
    level = re.search(r"(\d{1,3})级", foe.power_desc) if foe else None
    opponent = previous.get("level", int(level[1]) if level else ds.soul_power)
    d = previous or dict(guard=15, enemy=16, rescue=0, edge=0, level=opponent)
    d = dict(d)
    if foe:
        d.setdefault("opponent", foe.name)
    name = d.get("opponent")
    if targets:
        name = next((n for n, v in targets.items() if v and n in action), None) or next(
            (n for n, v in targets.items() if v), name
        )
        d["opponent"] = name
        selected = next((n for n in state.npcs if n.name == name), None)
        lvl = re.search(r"(\d{1,3})级", selected.power_desc) if selected else None
        opponent = int(lvl[1]) if lvl else ds.soul_power
    d["range"] = (
        "远"
        if re.search("拉开|远距|后撤", action)
        else "近"
        if re.search("近身|贴近|冲锋", action)
        else d.get("range", "近")
    )
    weather = getattr(state.save, "weather", "") or ""
    counter = (counters or {}).get(name)
    edge = d["edge"]
    bonus = {
        "属性": sheet(state)[stat]["bonus"],
        "难度": difficulty(state),
        "宿敌拆招": -3 if counter == mode else 0,
        "阵型": int(bool(team and "结阵" in action)),
        "协同": 1 if team else 0,
        "距离": (2 if flee or mode == "控场" else 0 if skill else -2) if d["range"] == "远" else 0,
        "天气": -2 if d["range"] == "远" and re.search("雨|雾|雪", weather) and not flee else 0,
        "境界差": pressure(ds.soul_power, opponent),
        "熟练": ds.growth.mastery.get(skill, 0) // 25,
        "疲劳": -(ds.growth.fatigue // 40),
    }
    r = dice.roll(stat, 14 if flee else 13, bonus, advantage=edge > 0, disadvantage=edge < 0)
    grade = r["grade"]
    d = {**d, "edge": int(mode == "控场" and grade >= 3 and edge != 1) if grade else -1}
    if grade <= 2:
        d["guard"] = max(0, d["guard"] - dice.die(6) - (2 if grade < 2 else 0))
    if cover and grade >= 2:
        d["rescue"] += 1
    hit = dice.die(10 if skill else 6) + 2 if grade >= 2 and not flee and not cover else 0
    reports = exchange(d, mode, grade, action, units, targets, name, hit)
    end = (
        "负伤落败"
        if not d["guard"]
        else "脱离战场"
        if flee and grade >= 3
        else "掩护成功"
        if d["rescue"] >= 3
        else "击退对方"
        if not d["enemy"]
        else ""
    )
    note = f"{end or mode} · 我方架势 {d['guard']} / 敌方 {d['enemy']} · 掩护 {d['rescue']}/3"
    r.update(
        kind="combat",
        before=previous,
        mode=mode,
        enemy_name=name,
        countered=counter == mode,
        aid={k: "" for k in units},
        battle={} if end else d,
        ended=end,
        team=team,
        skill=skill,
        fatigue=5,
        mp=-cost,
        allies=units,
        note=note + " " + "，".join(reports),
        gain=4 if end in ("掩护成功", "击退对方") else 0,
        status="受伤" if not d["guard"] else "",
    )
    return r

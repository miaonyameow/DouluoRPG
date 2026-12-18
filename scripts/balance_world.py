"""Offline deterministic regression scenarios for the world and combat rules."""

import calendar
import sqlite3
import statistics
from collections import Counter
from random import Random
from unittest.mock import patch
from balance_growth import matches, sample, tables
from app.schemas.director import WorldEventItem
from app.schemas.game import RumorItem
from app.services import bonds, conflict, dice, event_causality, gazette, lives, living, world_news
from app.services.npc_mind import Mind
from app.services.world_clock import advance, ordinal
from types import SimpleNamespace


def society(rng):
    cast = [
        (
            dict(
                power_desc="21级",
                life_status="alive",
                is_favorite=i < 75,
                affinity=22 if i < 150 else 0,
                known_by_player=i < 225,
                relationship="初识",
            ),
            Mind(),
        )
        for i in range(300)
    ]
    date = "斗罗历12650年1月1日"
    for month in range(360):
        days = calendar.monthrange(12650 + month // 12, month % 12 + 1)[1]
        next_date = advance(date, days)
        assert ordinal(next_date) - ordinal(date) == days
        date = next_date
        for person, mind in cast:
            lives.develop(person, mind, days, month + 1, date)
            assert 21 <= mind.life.get("level", 21) <= 99 and 0 <= mind.life.get("funds", 0) <= 200
            assert len(mind.knowledge) <= 6
    assert date == "斗罗历12680年1月1日"
    levels = []
    for group in "SABC":
        data = [m.life.get("level", 21) for p, m in cast if lives.tier(p) == group]
        assert len(data) == 75
        levels.append(statistics.median(data))
        print("30 years, 75 NPCs", group, "min/median/max", min(data), levels[-1], max(data))
    assert max(levels[:3])-min(levels[:3])<=4 and min(levels[:3])>21 and levels[3]==21
    axes = list(bonds.AXES)
    for i in range(10000):
        m = rng.choice(cast)[1]
        axis = rng.choice(axes)
        before = m.bond.get(axis, 0)
        bonds.adjust(m, {axis: rng.randint(-30, 30)})
        assert abs(m.bond[axis] - before) <= 8 and -100 <= m.bond[axis] <= 100
    print("10,000 relationship deltas bounded")


def news():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript("""CREATE TABLE saves(id, news_queue_json, current_date, current_location, era, living_json);
        CREATE TABLE npcs(id,save_id,current_location,life_status);
        INSERT INTO saves VALUES(1,'[]','','','douluo_1','{}');""")
    date = "斗罗历2637年12月30日"
    for i in range(1000):
        destination, lag = [("甲城", 0), ("甲城酒馆", 1), ("乙城", 3), ("乙城", 90)][i % 4]
        c.execute(
            "UPDATE saves SET current_date=?,current_location=?,living_json='{}',news_queue_json='[]'",
            (date, destination),
        )
        msg = RumorItem(title=str(i), content=f"报信{i}", location="甲城", date=date)

        def deliver(n, fresh):
            c.execute("UPDATE saves SET current_date=?", (advance(date, n),))
            return world_news.distribute(c, 1, fresh, [])[1]

        if lag:
            assert deliver(0, [msg]) == 0
            if lag <= 3:
                assert deliver(lag - 1, []) == 0
            assert not gazette.edition(living.load(c, 1))
        assert deliver(lag, [] if lag else [msg]) == 1
        assert deliver(lag + 1, []) == 0
        paper = gazette.edition(living.load(c, 1))
        assert [p["text"] for p in paper] == [msg.content]
    c.close()
    print("1,000 news deliveries verified, including 250 long skips")


def dependencies(rng):
    for i in range(1000):
        keys = ["d1_01_awakening_noding", "d1_02_shrek_enrollment", "d1_03_eight_spider_lances"]
        a, b, c = [
            WorldEventItem(
                id=j, save_id=i, era="douluo_1", event_key=k, title=k, scheduled_time="", canon_outcome=""
            )
            for j, k in enumerate(keys, 1)
        ]
        a.status = ["canon", "diverged", "cancelled", "pending"][i % 4]
        chain = [a, b, c]
        rng.shuffle(chain)
        event_causality.annotate(chain)
        assert b.dependency_state == ["ready", "disrupted", "disrupted", "waiting"][i % 4]
        assert c.dependency_state == "waiting"
        b.status = "canon" if a.status == "canon" else "diverged"
        event_causality.annotate(chain)
        assert c.dependency_state == ("ready" if a.status == "canon" else "disrupted")
    print("1,000 shuffled three-event dependency chains verified")


def intents():
    calm = [
        "翻开课本",
        "喝一口水",
        "整理衣袖",
        "望向窗外",
        "和同学打招呼",
        "画一张地图",
        "询问价格",
        "等朋友",
        "买些干粮",
        "记下日期",
    ]
    risky = [
        "调包令牌",
        "救出同伴",
        "趁他不备接近",
        "伪造通行证",
        "骗过守卫",
        "悄悄藏起暗器",
        "夺回旗帜",
        "偷换茶水",
    ]
    places = ["课桌边", "长廊上", "山脚下", "林中", "桥旁"]
    result = Counter()
    for place in places:
        for prefix in ["我打算", "我立刻", "我准备", "我试图", "我决定"]:
            for action, scene, label in (
                [(a, "午后", False) for a in calm]
                + [(a, "宴会", True) for a in risky]
                + [("看看四周", "潜入敌营", True), ("拿起杯子", "正在审讯", True)]
            ):
                result[label, conflict.risky(f"在{place}，{prefix}{action}。", scene)] += 1
    print("500 synthetic intent cases", dict(result))
    assert result[False, False] == result[True, True] == 250


def combat():
    for move in ("正面进攻", "诱敌反击", "精神牵制"):
        a, b, c = [matches(mode, 0, move, 9000) for mode in ("剧情", "标准", "硬核")]
        assert a > b > c and 0.40 < b < 0.75 and matches("标准", 10, move, 9000) < b
    print("108,000 duels finished")
    hero = sample(32)
    hero.npcs = [
        SimpleNamespace(
            name="云舟", affinity=15, known_by_player=True, life_status="alive", current_location="学院"
        )
    ]
    for action in ("进攻", "掩护撤离", "牵制", "撤退"):
        rates = []
        for ally in ("", "云舟"):
            outcomes = Counter()
            for i in range(1000):
                d = {}
                hero.character.douluo_state.growth.fatigue = 0
                for j in range(40):
                    r = conflict.fight(ally + action, hero, d)
                    d = r["battle"]
                    hero.character.douluo_state.growth.fatigue += r["fatigue"]
                    if not d:
                        outcomes[r["ended"]] += 1
                        break
            assert outcomes.total() == 1000
            rates.append(1 - outcomes["负伤落败"] / 1000)
        print(action, "solo/team success %", *[round(100 * x, 1) for x in rates])
        assert rates[1] >= rates[0] - 0.03


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    rng = Random(20261218)
    with patch.object(dice, "die", lambda sides=20: rng.randint(1, sides)):
        society(rng)
        news()
        dependencies(rng)
        intents()
        tables()
        combat()
    print("PASS")

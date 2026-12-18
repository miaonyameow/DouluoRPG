"""Integration-oriented checks in addition to balance_world.py. Does not open any campaign."""

from balance_growth import sample
from app.services import incidents, routine, bonds, lives, world_clock, dice
from app.services.npc_mind import Mind
from app.services.state_validator import _apply_cultivation_gain
from random import Random
from unittest.mock import patch
from collections import Counter


def progression(period):
    s = sample(2)
    s.save.current_date = "斗罗历12650年1月1日"
    s.character.douluo_state.growth.fatigue = 75
    d = {"settings": {"重要消息暂停": False}, "queue": []}
    week = "修课体修体修休"
    days = submits = 0
    while days < 1000:
        n = min(1000 - days, period)
        offset = days % 7
        r = routine.simulate(s, d, "【生活计划】｜" + str(n) + "｜" + week[offset:] + week[:offset])
        ds = s.character.douluo_state
        g = ds.growth
        routine.apply(r, g)
        d["practice_carry"] = r["carry"]
        g.fatigue += r["fatigue"]
        ds.current_mp += r["mp"]
        s.character.douluo_state = _apply_cultivation_gain(ds, r["gain"])[0]
        days += r["days"]
        submits += 1
        s.save.current_date = r["date"]
    ds = s.character.douluo_state
    outcome = (
        ds.soul_power,
        ds.cultivation_progress,
        ds.overflow_progress,
        ds.growth.training,
        ds.growth.fatigue,
        ds.current_mp,
    )
    print("1000 days", submits, "submissions", outcome)
    return outcome, submits


def cases():
    outcomes = Counter()
    for n in range(1000):
        start = 1000000 + n
        d = {}
        e = incidents.create(d, start, list(incidents.CASES)[n % 3], "甲城", span=n % 9 + 1)
        if n % 4 == 0:
            incidents.resolve(d, e, start, "成功", "亲赴")
        elif n % 4 == 1:
            incidents.resolve(d, e, start, "放弃", "旁观")
        elif n % 4 == 2:
            incidents.resolve(d, e, start, "延期", "延期")
        incidents.progress(d, start + 50, 50, "甲城")
        assert len(d["past"]) == (1 if n % 4 == 0 else 2)
        if len(d["past"]) > 1:
            assert d["past"][1]["parent"] == e["id"] and d["relief"]["甲城"] == d["past"][1]["id"]
        outcomes[d["past"][0]["result"]] += 1
    print("1000 decisions with downstream checks", outcomes)


def social():
    rng = Random(88)
    cast = [Mind() for _ in range(100)]
    count = 0
    for i in range(10000):
        m = cast[i % 100]
        e = dict(
            kind="witnessed",
            evidence=f"在城中目击第{i}次交涉",
            bond={k: rng.randint(-8, 8) for k in bonds.AXES},
        )
        bonds.witness(m, e, "斗罗历2637年6月1日", i)
        before = m.model_dump()
        bonds.witness(m, e, "斗罗历2637年6月1日", i)
        assert before == m.model_dump() and len(m.encounters) <= 12 and len(m.life["strong"]) <= 5
        if bonds.willing({"affinity": 20}, m):
            count += 1
    assert 0 < count < 10000
    print("10,000 witnessed interactions + duplicate deliveries; refusals", count)


def parallel_lives():
    profiles = []
    for fav in [False, True]:
        rng = Random(78)
        with patch.object(dice, "die", lambda sides=20: rng.randint(1, sides)):
            people = []
            for i in range(60):
                m = Mind()
                r = dict(
                    name=f"学员{i}",
                    power_desc="21级",
                    known_by_player=True,
                    is_favorite=fav,
                    life_status="alive",
                )
                lives.develop(r, m, 10957, 500, "斗罗历12680年1月1日")
                people.append(m.model_dump())
            profiles.append(people)
    assert profiles[0] == profiles[1]
    print("60 paired 30-year trajectories identical with/without favorite")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("requires assertions")
    one, n = progression(1)
    batch, k = progression(30)
    assert one == batch and k / n <= 0.3
    cases()
    social()
    parallel_lives()
    print("PASS")

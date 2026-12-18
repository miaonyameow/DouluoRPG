"""Exact outcome tables + seeded simulations using the production rule functions."""

import statistics
import sys
from itertools import product
from pathlib import Path
from random import Random
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.schemas.character import CharacterCreatePayload
from app.services import dice, duel, growth


def tables():
    cases = 0
    for dc in range(5, 31):
        for bonus in range(-10, 17):
            probs = []
            for edge in (-1, 0, 1):
                outcomes = [
                    dice.grade((min if edge < 0 else max)(faces), bonus, dc)
                    for faces in product(range(1, 21), repeat=1 + abs(edge))
                ]
                exact = 100 * sum(i >= 3 for i in outcomes) / len(outcomes)
                p = dice.chance(dc, bonus, edge)
                assert abs(exact - p) < 0.051
                probs.append(p)
                cases += len(outcomes)
            assert probs == sorted(probs)
    print("Enumerated", cases, "face outcomes, max display error <= 0.05 percentage points")
    assert [dice.chance(15, 4, e) for e in (-1, 0, 1)] == [25, 50, 75]
    print("DC15 +4 disadvantage/normal/advantage: 25 / 50 / 75 %")


def sample(level, mode="标准"):
    hero = CharacterCreatePayload.model_validate(
        {
            "douluo_state": {
                "soul_power": level,
                "innate_soul_power": 8,
                "current_mp": 90,
                "max_mp": 90,
                "growth": {"difficulty": mode},
            }
        }
    )
    return SimpleNamespace(
        character=hero, save=SimpleNamespace(enabled_mods=[], current_location="学院", quests=[]), npcs=[]
    )


def matches(mode, delta, move, n=3000):
    s = sample(32, mode)
    g = s.character.douluo_state.growth
    modes = {}
    init = {"name": "对手", "level": 32 + delta, "ally": 12, "foe": 12}
    for edge in [-1, 0, 1]:
        g.duel = dict(init, edge=edge)
        modes[edge] = next(c for c in duel.tactics(s) if c["title"] == move)
    won = 0
    turns = []
    for _ in range(n):
        g.duel = dict(init, edge=0)
        for t in range(1, 40):
            r = growth._execute(modes[g.duel["edge"]], s)
            g.duel = r["next_duel"]
            if not g.duel:
                won += r["won"]
                turns.append(t)
                break
    assert len(turns) == n
    print(
        mode,
        move,
        "level gap",
        delta,
        "win %",
        round(100 * won / n, 2),
        "mean turns",
        round(statistics.mean(turns), 2),
    )
    return won / n


def simulate():
    tables()
    rng = Random(20261218)
    with patch.object(dice, "die", lambda sides=20: rng.randint(1, sides)):
        standard = []
        for move in ["正面进攻", "诱敌反击", "精神牵制"]:
            rates = [matches(m, 0, move) for m in ("剧情", "标准", "硬核")]
            standard.append(rates[1])
            assert rates[0] > rates[1] > rates[2]
            assert matches("标准", 10, move) < rates[1]
        assert min(standard) > 0.40 and max(standard) < 0.75 and max(standard) - min(standard) < 0.16
        for lv in (1, 8, 29, 50, 89, 99):
            state = sample(lv)
            plan = next(c for c in growth.practice(state) if c["title"].startswith("闭关"))
            assert 1 <= plan["base"] <= plan["high"] <= 45
            print("30-day plan", lv, "base", plan["base"], "max", plan["high"])
    print("PASS")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    simulate()

"""Run with unittest discover -s tests -p soak_growth.py in backend. No external API."""

from collections import Counter
from random import Random
from time import monotonic
from unittest.mock import patch

from app.db import db_session
from app.services import dice
from test_stability import GameCase


class Progression(GameCase):
    def test_thousand_turns(self):
        rng = Random(20261218)
        self.create(
            current_date="斗罗历12650年6月1日",
            era="douluo_2",
            character={
                "gold_coins": 60,
                "douluo_state": {
                    "soul_power": 9,
                    "innate_soul_power": 8,
                    "martial_souls": [{"name": "竹", "type": "控制系"}],
                },
            },
        )
        counts = Counter()
        start = monotonic()

        def pick(prefix):
            return next((c for c in cards if c["title"].startswith(prefix) and not c.get("disabled")), None)

        with patch.object(dice, "die", lambda sides=20: rng.randint(1, sides)):
            for i in range(1, 1001):
                data = self.get("growth")
                cards = data["cards"]
                if pick("结束切磋"):
                    choice = (pick("施展") if i % 2 else pick("诱敌")) or pick("正面")
                elif data["fatigue"] >= 60:
                    choice = pick("扎营")
                elif pick("追踪") or pick("结束猎魂"):
                    choice = pick("邀请") or pick("吸收") or pick("狩猎") or pick("追踪") or pick("扎营")
                elif not counts["research"]:
                    choice = {"action": "【成长】研究｜竹刃｜将魂力沿竹叶边缘压缩", "kind": "research"}
                elif pick("自创"):
                    choice = pick("自创")
                elif i % 13 == 0 or not pick("闭关"):
                    choice = pick("切磋")
                elif i % 4 == 0 and pick("演练"):
                    choice = pick("演练")
                else:
                    choice = pick("闭关")
                self.assertIsNotNone(choice, (i, cards))
                counts[choice["kind"]] += 1
                mid = self.stream(content=choice["action"])
                self.finish(mid)
                if i % 50 == 0:
                    self.finish(mid)
                if i % 100 == 0:
                    state = self.get("state")
                    ds = state["character"]["douluo_state"]
                    g = ds["growth"]
                    self.assertEqual(state["save"]["current_turn"], i)
                    self.assertTrue(0 <= ds["current_mp"] <= ds["max_mp"])
                    self.assertTrue(0 <= g["fatigue"] <= 100 and 0 <= g["fate"] <= 5)
                    rings = len(ds["martial_souls"][0]["rings"])
                    self.assertLessEqual(rings, min(9, ds["soul_power"] // 10))
                    print(
                        i,
                        "level",
                        ds["soul_power"],
                        "rings",
                        rings,
                        "wins",
                        g["victories"],
                        "fatigue",
                        g["fatigue"],
                        "elapsed",
                        round(monotonic() - start, 1),
                        flush=True,
                    )
        print(dict(counts), flush=True)
        self.assertGreaterEqual(rings, 4)
        self.assertEqual(g["research"]["竹刃"], 100)
        self.assertGreater(g["victories"], 0)
        self.assertEqual(self.c.get("/api/campaigns/pending").json(), [])
        raw = self.c.get(f"/api/campaigns/{self.sid}/export")
        copy = self.c.post(
            "/api/campaigns/import", content=raw.content, headers={"Content-Type": "application/json"}
        )
        self.assertEqual(copy.status_code, 201, copy.text[:200])
        sid = copy.json()["id"]
        self.assertEqual(self.c.get(f"/api/saves/{sid}/state").json()["character"]["douluo_state"], ds)
        with db_session() as conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertFalse(conn.execute("PRAGMA foreign_key_check").fetchall())
        print("20 re-settlements, archive roundtrip, SQLite integrity and foreign keys OK", flush=True)

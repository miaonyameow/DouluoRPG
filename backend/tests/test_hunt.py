from unittest.mock import patch

from app.services import dice
from test_stability import GameCase


class Hunt(GameCase):
    def run_card(self, title):
        c = next(c for c in self.get("growth")["cards"] if c["title"].startswith(title))
        self.finish(self.stream(content=c["action"]))

    def test_hunt(self):
        self.create(
            character={
                "gold_coins": 8,
                "douluo_state": {"soul_power": 10, "martial_souls": [{"name": "松针"}]},
            }
        )
        with patch.object(dice, "die", return_value=20):
            self.run_card("追踪")
            self.run_card("邀请")
            self.run_card("狩猎")
        with patch.object(dice, "die", return_value=1):
            self.run_card("吸收")

        def state():
            return self.get("state")["character"]["douluo_state"]

        self.assertFalse(state()["martial_souls"][0]["rings"])
        self.assertEqual(self.get("state")["character"]["gold_coins"], 3)
        with patch.object(dice, "die", return_value=20):
            for key in ("追踪", "狩猎", "吸收"):
                self.run_card(key)
        self.assertEqual(state()["martial_souls"][0]["rings"][0]["age"], 320)
        self.assertFalse(state()["is_bottleneck"])
        self.assertFalse(state()["growth"]["hunt"])

    def test_exact_chance(self):
        self.assertEqual([dice.chance(15, 4, i) for i in [-1, 0, 1]], [25, 50, 75])

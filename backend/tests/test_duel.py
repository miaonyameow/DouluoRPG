from unittest.mock import patch

from app.services import dice
from test_stability import GameCase


class Duel(GameCase):
    def test_exchange(self):
        self.create(
            character={
                "douluo_state": {
                    "soul_power": 8,
                    "martial_souls": [{"name": "云", "innate_skills": ["云刃"]}],
                }
            }
        )

        def play(title):
            self.finish(self.stream(content="【成长】" + title))
            return self.get("state")["character"]["douluo_state"]

        a = play("切磋 · 同阶陪练 Lv.8")
        with patch.object(dice, "die", side_effect=[18, 4, 19, 20, 7]):
            b = play("诱敌反击")
            self.assertEqual(b["growth"]["duel"]["edge"], 1)
            c = play("施展 · 云刃")
        self.assertGreater(a["current_mp"], c["current_mp"])
        self.assertEqual(c["growth"]["mastery"]["云刃"], 3)
        self.assertFalse(c["growth"]["duel"])
        self.assertEqual(c["growth"]["victories"], 1)
        self.assertNotIn("交锋", [x["group"] for x in self.get("growth")["cards"]])

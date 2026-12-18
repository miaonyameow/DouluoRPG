from unittest.mock import patch

from app.services import dice
from test_stability import GameCase


class Fortune(GameCase):
    def test_reroll(self):
        self.create(character={"douluo_state": {"soul_power": 10, "martial_souls": [{"name": "玉"}]}})
        with patch.object(dice, "die", return_value=1):
            old = self.stream(content="【成长】追踪玉 · 第1环 · 320 年岩甲龟")
            self.finish(old)
        self.assertEqual(self.get("growth")["reroll"], 1)
        with patch.object(dice, "die", return_value=20):
            mid = self.stream("rewrite/stream", message_id=old, fate_reroll=True)
            self.finish(mid)
            self.finish(mid)
        data = self.get("growth")
        self.assertEqual(data["fate"], 0)
        self.assertTrue(any(c["title"].startswith("狩猎") for c in data["cards"]))
        with patch.object(dice, "die", side_effect=[20, 3]):
            self.finish(self.stream(content="【成长】狩猎玉 · 第1环 · 320 年岩甲龟"))
        self.assertEqual(len(self.get("state")["character"]["soul_bones"]), 1)

    def test_mutation(self):
        self.create(character={"douluo_state": {"martial_souls": [{"name": "玉"}]}})
        with patch.object(dice, "die", side_effect=[3, 1]):
            self.finish(self.stream(content="【成长】精神冥想 · 7天"))
        self.assertIn("变异+1", self.get("growth")["stats"]["精神"]["sources"])

from unittest.mock import patch

from app.services import dice
from test_stability import GameCase


class Skills(GameCase):
    def test_persistent_project(self):
        self.create(character={"douluo_state": {"soul_power": 9, "martial_souls": [{"name": "竹"}]}})

        def ds():
            return self.get("state")["character"]["douluo_state"]

        with patch.object(dice, "die", return_value=1):
            self.finish(self.stream(content="【成长】研究｜竹刃｜将魂力沿竹叶边缘压缩"))
        self.assertEqual(ds()["growth"]["research"]["竹刃"], 5)
        self.assertNotIn("竹刃", ds()["martial_souls"][0]["innate_skills"])
        with patch.object(dice, "die", return_value=20):
            for _ in range(4):
                self.finish(self.stream(content="【成长】自创 · 竹刃"))
        self.assertIn("竹刃", ds()["martial_souls"][0]["innate_skills"])
        self.finish(self.stream(content="【成长】演练 · 竹刃"))
        self.assertEqual(ds()["growth"]["mastery"]["竹刃"], 12)
        self.post("rollback", target_turn=2).raise_for_status()
        self.assertNotIn("竹刃", ds()["martial_souls"][0]["innate_skills"])

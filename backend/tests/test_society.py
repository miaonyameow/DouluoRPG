from test_stability import GameCase
from unittest.mock import patch
from app.services.society import entries


class Society(GameCase):
    def test_status_and_funds(self):
        self.create(current_location="青石城学院", current_date="斗罗历2637年3月1日")
        action = self.get("living")["groups"][0]["action"]
        with patch("app.services.dice.die", return_value=20):
            mid = self.stream(content=action)
            self.finish(mid)
            self.finish(mid)
        group = self.get("living")["groups"][0]
        self.assertEqual((group["rank"], group["funds"]), ("助教", 9))
        self.assertEqual(self.get("state")["character"]["gold_coins"], 3)
        self.assertEqual(next(entries({"groups": {"青石城·学院": {"rep": 25}}}, "另一城"))["rep"], 0)

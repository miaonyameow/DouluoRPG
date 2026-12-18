from app.services.growth import advance
from test_stability import GameCase


class Training(GameCase):
    def test_plan_and_rollback(self):
        self.create(current_date="斗罗历12650年12月24日")
        self.turn()
        before = self.get("state")
        mid = self.stream(content="【成长】闭关修炼 · 30天")
        self.finish(mid)
        self.finish(mid)
        state = self.get("state")
        self.assertEqual(state["save"]["current_date"], "斗罗历12651年1月23日")
        ds = state["character"]["douluo_state"]
        self.assertGreater(ds["cultivation_progress"], 0)
        self.assertEqual(ds["growth"]["fatigue"], 60)
        self.assertEqual(state["character"]["gold_coins"], 10)
        self.finish(self.stream(content="扎营休息"))
        self.assertEqual(self.get("growth")["fatigue"], 15)
        self.post("rollback", target_turn=1).raise_for_status()
        self.assertEqual(before["character"], self.get("state")["character"])

    def test_calendar(self):
        self.assertEqual(advance("斗罗历22652年2月", 29), "斗罗历22652年3月1日")
        self.assertIsNone(advance("未知", 30))

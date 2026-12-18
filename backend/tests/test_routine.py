from test_stability import GameCase
from app.services import living
from app.db import db_session
from app.services.world_clock import ordinal


class Routine(GameCase):
    def test_pause_and_resume(self):
        self.create(
            current_date="斗罗历12650年7月30日", character={"douluo_state": {"growth": {"fatigue": 88}}}
        )
        with db_session() as c:
            d = living.load(c, self.sid)
            living.enqueue(d, ordinal("斗罗历12650年8月2日"), "约定", "课后")
            living.save(c, self.sid, d)
        mid = self.stream(content="【生活计划】｜14｜修体课修修休修")
        self.finish(mid)
        self.finish(mid)
        s = self.get("living")
        self.assertTrue(s["resume"].startswith("【生活计划】｜11｜"))
        self.assertEqual(s["date"], "斗罗历12650年8月2日")
        self.assertEqual(self.get("growth")["fatigue"], 47)
        self.finish(self.stream(content=s["resume"]))
        self.assertEqual(self.get("living")["resume"], "")
        self.post("rollback", target_turn=1).raise_for_status()
        self.assertEqual(self.get("living")["resume"], s["resume"])

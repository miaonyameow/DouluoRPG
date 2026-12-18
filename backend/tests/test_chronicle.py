from test_stability import GameCase
from app.db import db_session


class Chronicle(GameCase):
    def test_public_consequences(self):
        self.turn()
        with db_session() as c:
            for text, visible in [("秘密身份", 0), ("开放商路", 1)]:
                c.execute(
                    "INSERT INTO butterfly_logs(save_id,trigger_turn,cause,world_truth,known_by_player) VALUES(?,1,?,?,?)",
                    (self.sid, "隐藏原因", text, visible),
                )
        page = self.get("living")
        self.assertEqual(page["ripples"], [dict(turn=1, text="开放商路", action="look")])
        self.assertNotIn("隐藏原因", str(page))
        self.assertEqual(self.c.get("/api/destiny").json()["paths"][0]["moments"], ["启程"])
        self.assertEqual(len(page["moments"]), 1)

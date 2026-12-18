from unittest.mock import patch
from test_stability import GameCase
from app.db import db_session
from app.services import living
from app.services.npc_mind import read_mind


class Episode(GameCase):
    def start(self, **kw):
        self.create(
            **dict(
                dict(
                    current_date="斗罗历2637年1月1日",
                    current_location="青石城",
                    initial_npcs=[dict(name="小青", power_desc="21级")],
                ),
                **kw,
            )
        )

    def act(self, cmd):
        self.finish(self.stream(content=cmd))
        return self.get("living")

    def edit(self, op, **args):
        r = self.post("living?expected=" + str(self.get("living")["revision"]), op=op, **args)
        self.assertEqual(r.status_code, 200, r.text[:250])
        return r.json()

    def trouble(self, mode="真实大陆", injury=3):
        self.start(initial_npcs=[dict(name="小青", power_desc="21级", personality_anchor="要强")])
        self.edit("settings", settings=self.get("living")["presets"][mode])
        from app.services.npc_mind import persist

        with db_session() as c:
            row = c.execute("SELECT * FROM npcs WHERE save_id=?", (self.sid,)).fetchone()
            m = read_mind(row)
            m.life.update(injury=injury, proud=True, since=1, funds=1)
            persist(c, row, m)
        return self.act("【生活计划】｜1｜休休休休休休休")["incidents"][0]

    def test_rescue_and_missed_rescue(self):
        for mode in ["真实大陆", "主角传奇"]:
            with patch("app.services.dice.die", return_value=1):
                e = self.trouble(mode)
                self.assertNotIn("筹款", str(e))
                self.act("【生活计划】｜7｜休休休休休休休")
                self.assertEqual(
                    self.get("state")["npcs"][0]["life_status"], "alive" if mode == "主角传奇" else "dead"
                )
                if mode == "主角传奇":
                    self.assertIn("获救", str(self.act(e["actions"][0])["past"]))

    def test_earned_position(self):
        with patch("app.services.dice.die", return_value=19):
            e = self.trouble(injury=0)
            self.assertIn("通过考核", str(self.act(e["actions"][0])["past"]))

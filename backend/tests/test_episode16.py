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

    def test_investigation_before_relief(self):
        self.start(initial_npcs=[])
        p = self.act("【生活计划】｜90｜休休休休休休休")
        p = self.act(p["incidents"][0]["actions"][-1])
        for i in range(2):
            self.assertNotIn("朽木", str(p))
            p = self.act(p["cases"][0]["action"])
        self.assertIn("朽木", str(p))
        p = self.act("【生活计划】｜7｜休休休休休休休")
        self.assertIn("提交证据", str(p["incidents"]))
        p = self.act(p["incidents"][0]["actions"][0])
        self.assertEqual(p["past"][0]["parent"], 1)
        self.assertIn("恢复", str(self.c.get("/api/destiny").json()))

    def test_timing_independent(self):
        from app.services.incidents import progress

        a, b = {}, {}
        progress(a, 1000500, 500, "甲城")
        for i in range(1, 501):
            progress(b, 1000000 + i, 1, "甲城")
        self.assertEqual(a["past"], b["past"])
        self.assertTrue(a["relief"])

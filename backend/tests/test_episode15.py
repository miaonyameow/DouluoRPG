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

    def test_three_terms_and_seniority(self):
        self.start(initial_npcs=[])
        p = self.act("【学务】｜申请入学")
        for i in range(3):
            p = self.act("【生活计划】｜30｜课课课课休休休")
            if p["resume"]:
                p = self.act(p["resume"])
            e = next(x for x in p["incidents"] if "期末" in x["title"])
            p = self.act(e["actions"][0])
        self.assertTrue(p["school"]["graduate"])
        self.assertEqual(p["groups"][0]["rank"], "助教")
        self.assertIn("【学务】｜争取拨款·学院", p["campus"])

    def test_missed_exam_repeats(self):
        self.start()
        self.act("【学务】｜申请入学")
        p = self.act("【生活计划】｜60｜休休休休休休休")
        self.assertEqual(p["school"]["study"], 0)
        p = self.act(p["resume"])
        self.assertEqual(p["school"]["failures"], 1)
        self.assertEqual(p["school"]["term"], 1)

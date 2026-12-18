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

    def test_stop_delay_act_rewind(self):
        self.start()
        p = self.act("【生活计划】｜90｜休休休休休休休")
        self.assertIn("｜23｜", p["resume"])
        e = p["incidents"][0]
        p = self.act(e["actions"][2])
        self.assertNotEqual(e["end"], p["incidents"][0]["end"])
        self.assertEqual(len(p["incidents"][0]["actions"]), 3)
        p = self.act(e["actions"][0])
        self.assertEqual(p["groups"][1]["rep"], 5)
        self.assertFalse(p["incidents"])
        self.post("rollback", target_turn=1).raise_for_status()
        self.assertEqual(self.get("living")["incidents"][0], e)

    def test_wait_and_expire(self):
        for mode in ["主角传奇", "命运无常", "真实大陆"]:
            self.start()
            self.edit("settings", settings=self.get("living")["presets"][mode])
            p = self.act("【生活计划】｜90｜休休休休休休休")
            if p["resume"]:
                p = self.act(p["resume"])
            self.assertEqual(any("断桥" in e["title"] for e in p["incidents"]), mode == "主角传奇")
            if not p["incidents"]:
                self.assertTrue(any(x["result"]=="错过" and "断桥" in x["title"] for x in p["past"]))

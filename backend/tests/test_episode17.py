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

    def test_rival_learns_after_time_and_payment(self):
        self.start()
        with patch("app.services.dice.die", side_effect=lambda sides=20: sides):
            p = self.act("主动迎战小青")
            for i in range(4):
                if p["battle"]:
                    p = self.act("进攻")
            self.assertEqual(p["people"][0]["losses"], 1)
            self.act("【生活计划】｜30｜休休休休休休休")
            self.act("主动迎战小青")
            self.assertIn("宿敌拆招-3", str(self.get("messages")))

    def test_transfer_and_reunion(self):
        from app.services.npc_mind import apply_social

        self.start(character=dict(categorized_inventory=dict(tokens=[dict(name="玉簪", origin="家传")])))
        self.edit("send", name="小青", token="玉簪", text="珍重")
        p = self.act("【生活计划】｜1｜休休休休休休休")
        self.assertEqual(len(p["relics"]), 2)
        with db_session() as c:
            for i, date in enumerate(["2637年1月1日", "2638年1月1日"]):
                apply_social(
                    c,
                    self.sid,
                    [dict(name="小青", kind="witnessed", evidence="小青点头")],
                    day_delta=i * 365,
                    date=date,
                    turn=i + 1,
                    narrative="小青点头",
                    scene="青石城",
                )
        self.assertIn("365", self.get("living")["people"][0]["reunion"])

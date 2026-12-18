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

    def test_parcel_and_keep(self):
        self.start(character=dict(gold_coins=12, categorized_inventory=dict(tokens=[dict(name="琉璃珠")])))
        p = self.edit("send", name="小青", gold=4, token="琉璃珠", wait=2, text="理想是什么？")
        self.assertEqual(self.get("state")["character"]["gold_coins"], 8)
        self.assertFalse(p["tokens"])
        p = self.act("【生活计划】｜2｜休休休休休休休")
        self.assertFalse(p["log"])
        p = self.act("【生活计划】｜4｜休休休休休休休")
        self.assertIn("我想", p["log"][0]["text"])
        self.assertTrue(self.edit("keep", id=p["log"][0]["id"])["saved"])
        with db_session() as c:
            m = read_mind(c.execute("SELECT * FROM npcs WHERE save_id=?", (self.sid,)).fetchone())
            self.assertEqual(m.life["tokens"][0]["name"], "琉璃珠")
            self.assertEqual(m.life["funds"], 12)

    def test_promise_and_invite(self):
        self.start(initial_npcs=[dict(name="小青", affinity=30)])
        p = self.act("我答应小青7天后一起切磋")
        self.assertTrue(p["promises"])
        self.act("【生活计划】｜7｜休休休休休休休")
        p = self.act("【生活计划】｜30｜休休休休休休休")
        e = next(x for x in p["incidents"] if "邀约" in x["title"])
        self.assertIn("共同演练", str(self.act(e["actions"][0])["past"]))

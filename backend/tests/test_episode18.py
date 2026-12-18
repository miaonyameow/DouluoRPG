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

    def test_old_false_positives_and_negatives(self):
        from app.services.conflict import risky

        for s in ["我把手伸进路人的钱袋", "把两张卷子对调", "潜入小院"]:
            self.assertTrue(risky(s, ""))
        for s in ["校服换成常服", "翻看《陷阱入门》"]:
            self.assertFalse(risky(s, "宿舍"))

    def test_ally_and_two_enemies(self):
        self.start(initial_npcs=[dict(name="阿湘", affinity=22), dict(name="霜狼"), dict(name="黑熊")])
        with patch("app.services.dice.die", side_effect=lambda sides=20: sides):
            p = self.act("主动迎战霜狼和黑熊，阿湘协同，拉开距离")
            self.assertEqual(p["battle"]["units"]["阿湘"]["mp"], 4)
            self.assertEqual(p["battle"]["range"], "远")
            self.assertEqual(len(p["battle"]["targets"]), 2)
            p = self.act("近身攻击黑熊")
            self.assertEqual(p["battle"]["units"]["阿湘"]["mp"], 2)
            self.assertEqual(p["battle"]["targets"]["黑熊"], 6)

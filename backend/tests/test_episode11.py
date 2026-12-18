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

    def test_favorite_never_buffs_or_reveals(self):
        from app.services.lives import develop
        from app.services.npc_mind import Mind

        row = dict(
            name="青石",
            life_status="alive",
            power_desc="武魂：竹，21级",
            known_by_player=True,
            affinity=0,
            relationship="",
        )
        a, b = Mind(), Mind()
        with patch("app.services.dice.die", return_value=18):
            for fav, m in [(True, a), (False, b)]:
                develop(dict(row, is_favorite=fav), m, 360, 1, "斗罗历2637年12月31日")
        self.assertEqual(a, b)
        self.assertGreater(a.life["level"], 21)
        self.assertEqual(len(a.life["attributes"]), 6)
        self.assertGreater(a.life["skills"][0]["mastery"], 0)

    def test_hunt_injures_costs_then_recovers(self):
        from app.services.lives import develop
        from app.services.npc_mind import Mind

        m = Mind()
        row = dict(name="星", life_status="alive", power_desc="30级", known_by_player=True)
        with patch("app.services.dice.die", return_value=1):
            develop(row, m, 15, 1, "斗罗历2637年5月20日")
        self.assertEqual(m.life["injury"], 3)
        self.assertEqual(m.life["funds"], 2)
        with patch("app.services.dice.die", return_value=19):
            develop(row, m, 60, 2, "斗罗历2637年7月19日")
        self.assertEqual(m.life["injury"], 0)
        self.assertEqual(m.life["rings"], 3)

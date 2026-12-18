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

    def test_peers_visible_and_stance(self):
        self.start(
            initial_npcs=[dict(name="青"), dict(name="竹"), dict(name="幕后", known_by_player=False)]
        )
        self.edit("stance", name="青", value="疏远")
        page = self.act("【生活计划】｜30｜休休休休休休休")
        self.assertTrue(any(x["links"] for x in page["people"]))
        self.assertNotIn("幕后", str(page))
        self.assertEqual(page["people"][0]["stance"], "疏远")
        self.assertIn("划清界限", self.post("turn/stream", content="主动迎战，和青一起进攻").text)

    def test_fear_overrides_affinity_and_strong_memory_survives(self):
        from app.services.bonds import witness, willing
        from app.services.npc_mind import Mind

        m = Mind()
        for n in range(20):
            witness(
                m, dict(kind="witnessed", evidence=str(n), bond={"畏惧": 8 if n < 2 else 0}), "2637年1月", n
            )
        self.assertEqual(willing({"affinity": 80}, m), "心怀畏惧")
        self.assertEqual(m.life["strong"][0]["quote"], "0")
        self.assertEqual(len(m.encounters), 12)

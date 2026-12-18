from unittest.mock import patch
from app.db import db_session
from app.services.npc_mind import apply_social
from app.services import world_news, living
from app.schemas.game import RumorItem
from app.services.save_archive import validate_row
from test_stability import GameCase


class WorldLimits(GameCase):
    def setUp(self):
        super().setUp()
        self.create(
            current_date="斗罗历2637年4月1日", current_location="甲城", initial_npcs=[{"name": "云舟"}]
        )
        with db_session() as c:
            c.execute(
                "UPDATE npcs SET is_favorite=1,power_desc='21级魂师',current_location='甲城' WHERE save_id=?",
                (self.sid,),
            )

    def test_letter_interrupt_exactly_once(self):
        mid = self.stream(content="【生活计划】｜60｜休休休休休休休")
        self.finish(mid)
        self.finish(mid)
        page = self.get("living")
        self.assertEqual(page["date"], "斗罗历2637年5月1日")
        self.assertEqual(page["resume"], "【生活计划】｜30｜休休休休休休休")
        self.assertEqual([x["kind"] for x in page["log"]], ["来信"])
        self.finish(self.stream(content=page["resume"]))
        self.assertEqual(len(self.get("living")["log"]), 2)

    def test_skipping_a_promise_can_have_consequences(self):
        page = self.get("living")
        page = self.post(
            f"living?expected={page['revision']}", op="settings", settings=page["presets"]["命运无常"]
        ).json()
        self.post(
            f"living?expected={page['revision']}", op="promise", name="云舟", text="相见", days=1
        ).raise_for_status()
        self.finish(self.stream(content="【生活计划】｜7｜课修修休休休休"))
        page = self.get("living")
        self.assertEqual(page["promises"][0]["status"], "已失约")
        self.assertEqual(page["resume"], "")

    def test_growth_hidden_until_reunion(self):
        with db_session() as c, patch("app.services.dice.die", return_value=19):

            def power():
                return c.execute("SELECT power_desc FROM npcs WHERE save_id=?", (self.sid,)).fetchone()[0]

            apply_social(c, self.sid, [], day_delta=90, date="斗罗历2637年6月30日", turn=1)
            quote = "云舟在场。"
            for place, expected in [("乙城", "21级魂师"), ("甲城", "22级魂师")]:
                apply_social(
                    c,
                    self.sid,
                    [dict(name="云舟", kind="witnessed", evidence=quote)],
                    day_delta=0,
                    date="斗罗历2637年6月30日",
                    turn=2,
                    scene=place,
                    narrative=quote,
                )
                self.assertEqual(power(), expected)

    def test_report_survives_long_skip(self):
        with db_session() as c:
            news = RumorItem(title="异乡", content="找到线索", location="乙城")
            self.assertEqual(world_news.distribute(c, self.sid, [news], [])[1], 0)
            c.execute("UPDATE saves SET current_date='斗罗历2637年7月1日' WHERE id=?", (self.sid,))
            self.assertEqual(world_news.distribute(c, self.sid, [], [])[1], 1)
            self.assertEqual(world_news.distribute(c, self.sid, [], [])[1], 0)
            self.assertEqual(len(living.load(c, self.sid)["paper"]), 1)

    def test_invalid_queue(self):
        for raw in ["[]", '{"queue":[{}]}', '{"settings":{"x":0}}']:
            with self.assertRaises(ValueError):
                validate_row({"living_json": raw}, {"living_json"})


class Appointment(GameCase):
    def test_prevent_immediate_or_duplicate_credit(self):
        self.create(current_date="斗罗历2637年4月1日", initial_npcs=[{"name": "云舟"}])

        def write(op, **kwargs):
            return self.post(
                "living?expected=" + str(self.get("living")["revision"]), op=op, name="云舟", **kwargs
            )

        p = write("promise", text="出游", days=7).json()["promises"][0]
        self.assertFalse(p["due"])
        self.assertEqual(write("promise", text="出游", days=7).status_code, 409)
        self.assertEqual(write("honor", id=p["id"]).status_code, 409)
        self.finish(self.stream(content="【生活计划】｜7｜课课休修修修休"))
        self.assertTrue(self.get("living")["promises"][0]["due"])
        write("honor", id=p["id"]).raise_for_status()
        self.assertEqual(write("honor", id=p["id"]).status_code, 409)

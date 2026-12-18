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

    def test_daily_and_batch_equal(self):
        results = []
        for n in (1, 21):
            self.start(
                initial_npcs=[], character=dict(douluo_state=dict(soul_power=12, innate_soul_power=8))
            )
            self.edit("pulse", interval=16)
            week = "修课技修体修休"
            for day in range(0, 21, n):
                i = day % 7
                p = self.act(f"【生活计划】｜{n}｜" + week[i:] + week[:i])
            ds = self.get("state")["character"]["douluo_state"]
            results.append(
                (
                    ds["cultivation_progress"],
                    ds["current_mp"],
                    ds["growth"]["fatigue"],
                    ds["growth"]["training"],
                    p["date"],
                )
            )
            self.assertEqual(p["summary"]["days"], n)
        self.assertEqual(results[0], results[1])

    def test_training_credit_survives_split_plan(self):
        self.start()
        self.act("【学务】｜申请入学")
        for i in range(3):
            p = self.act("【生活计划】｜1｜体休休休休休休")
            self.assertEqual(p["school"]["study"], (i + 1) // 2)
        p = self.act("【生活计划】｜27｜课课休休休休休")
        exam = next(e for e in p["incidents"] if "期末" in e["title"])
        self.act(exam["actions"][0])
        self.assertEqual(self.act("【生活计划】｜1｜体休休休休休休")["school"]["study"], 0)

    def test_calendar_and_stance_guards(self):
        from app.services.save_archive import validate_row

        for raw in ['{"windows":[{}]}', '{"pulse":0}', '{"practice_carry":-2}']:
            with self.assertRaises(ValueError):
                validate_row(dict(living_json=raw), {"living_json"})
        self.start()
        p = self.edit("settings", settings=self.get("living")["presets"]["主角传奇"])
        self.assertEqual(
            self.post("living?expected=" + str(p["revision"]), op="pulse", interval=0).status_code, 422
        )
        p = self.act("【生活计划】｜90｜休休休休休休休")
        self.assertEqual(p["incidents"][0]["end"], "等你决定")

    def test_same_tick_delivery_before_first_growth(self):
        self.start()
        self.edit("send", name="小青", text="最近可好")
        with db_session() as c:
            d = living.load(c, self.sid)
            d["queue"][0]["suggested"] = "下课就来找你。"
            living.save(c, self.sid, d)
            living.tick(c, self.sid, "斗罗历2637年1月3日", 2, 1)
        self.assertIn("下课就来", str(self.get("living")["log"]))

    def test_live_fallback(self):
        self.start(initial_npcs=[dict(name="云舟", personality_anchor="要强")])
        self.edit("send", name="云舟", text="是否接受无偿资助")
        from app.services.npc_mind import apply_social

        with db_session() as c:
            apply_social(
                c,
                self.sid,
                [],
                day_delta=0,
                date="斗罗历2637年1月1日",
                turn=1,
                narrative="云舟正低头擦拭着腕上的一圈勒痕，听完你的话，擦手的动作忽然停住。",
                scene="青石城",
            )
        p = self.act("【生活计划】｜7｜休休休休休休休")
        self.assertIn("自己挣", str(p["log"]))
        self.assertEqual(len(p["people"][0]["events"]), 1)

    def test_calendar_age_does_not_double_count(self):
        self.start(current_date="斗罗历2637年12月31日", character=dict(profile=dict(age=12)))
        self.act("【生活计划】｜7｜休休休休休休休")
        self.act("【生活计划】｜7｜休休休休休休休")
        self.assertEqual(self.get("state")["character"]["profile"]["age"], 13)

    def test_three_modes_and_narrative(self):
        from app.services import lives, incidents

        counts = []
        for name in ["主角传奇", "真实大陆", "命运无常"]:
            d = {"settings": lives.PRESETS[name]}
            incidents.progress(d, 1000365, 365, "青石城")
            counts.append((len(d.get("past", [])), len(d.get("windows", []))))
        self.assertEqual(counts[0], (0, 1))
        self.assertGreater(counts[2][0], counts[1][0])
        self.assertGreater(counts[1][0], counts[0][0])

    def test_lost_letter_refunds_once(self):
        self.start(character=dict(gold_coins=9))
        self.edit("send", name="小青", gold=5, wait=2, text="珍重")
        with db_session() as c:
            c.execute("UPDATE npcs SET life_status='missing' WHERE save_id=?", (self.sid,))
        mid = self.stream(content="【生活计划】｜7｜休休休休休休休")
        self.finish(mid)
        self.finish(mid)
        self.assertEqual(self.get("state")["character"]["gold_coins"], 9)
        self.assertEqual(self.get("living")["log"][0]["kind"], "退信")

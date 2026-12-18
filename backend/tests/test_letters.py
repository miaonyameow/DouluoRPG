from test_stability import GameCase


class Letters(GameCase):
    def test_transit_promise_and_rewind(self):
        self.create(
            current_date="斗罗历2637年4月1日",
            current_location="甲城",
            initial_npcs=[{"name": "林"}, {"name": "隐", "known_by_player": False}],
        )

        def post(op, name="林", **kw):
            return self.post(
                "living?expected=" + str(self.get("living")["revision"]), op=op, name=name, **kw
            )

        self.assertEqual(post("send", "隐", text="秘密").status_code, 409)
        post("send", text="近来可好").raise_for_status()
        post("promise", text="一起上课", days=1).raise_for_status()
        self.assertNotIn("展信", str(self.get("living")))
        self.finish(self.stream(content="【生活计划】｜14｜修修修修修修休"))
        s = self.get("living")
        self.assertEqual(s["date"], "斗罗历2637年4月2日")
        post("honor", id=s["promises"][0]["id"]).raise_for_status()
        self.finish(self.stream(content=s["resume"]))
        self.assertIn("展信", str(self.get("living")))
        self.post("rollback", target_turn=1).raise_for_status()
        self.assertNotIn("展信", str(self.get("living")))
        self.assertEqual(self.get("living")["promises"][0]["status"], "待履行")

from test_stability import GameCase


class Difficulty(GameCase):
    def test_stale_and_history(self):
        self.create(character={"douluo_state": {"soul_power": 10, "martial_souls": [{"name": "风"}]}})
        sheet = self.get("growth")
        query = self.path + "growth/difficulty?name=剧情&expected=" + str(sheet["revision"])
        updated = self.c.put(query)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(self.c.put(query).status_code, 409)
        c = next(c for c in updated.json()["cards"] if c["title"].startswith("追踪"))
        self.assertEqual(c["bonuses"]["难度"], 3)
        self.finish(self.stream(content=c["action"]))
        self.assertIn("难度+3", self.get("growth")["history"][0]["text"])

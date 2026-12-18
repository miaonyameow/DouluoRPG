from test_stability import GameCase


class FirstVisit(GameCase):
    def test_core_starts_without_addons(self):
        self.create(era="douluo_2")
        self.assertEqual(self.c.get("/api/mods").json(), [])
        self.assertEqual(self.get("state")["character"]["mod_states"], {})
        self.assertEqual(self.c.get("/api/spells/meta").status_code, 404)
        self.post("memories", memory_type="HEM", summary_text="自己的世界事实").raise_for_status()
        self.assertIn("自己的世界事实", str(self.get("memories")))

    def test_generation_probe_without_profile_never_mutates_save(self):
        before = self.stats()
        response = self.c.post("/api/config/test-generation")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(before, self.stats())

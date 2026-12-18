import json

from app import db
from test_stability import GameCase


PIXEL = {
    "enabled": True, "face": 2, "bg": 4, "mantle": 6, "boot": "#773311",
    "cape": "#777aaa", "metal": "#dabc9a", "charm": "#ef6543",
}
LOOK = {"hair_style": "straight", "outfit_style": "uniform", "accessory": "flower",
        "hair_color": "#393e60", "eye_color": "#654321", "pixel": PIXEL}


class AvatarTests(GameCase):
    def test_old_save_avatar_only_and_round_trip(self):
        original_path = self.path
        self.create(character={"name": "旅人", "gold_coins": 197,
                               "profile": {"appearance": "青衣", "age": 22}})
        self.turn()
        with db.db_session() as conn:
            conn.execute("UPDATE characters SET avatar_config_json=? WHERE save_id=?",
                         (json.dumps({"other_mod": {"keep": 1}, "body_type": "feminine"}), self.sid))
        before = self.get("state")
        self.assertIsNone(before["character"]["avatar_config"]["pixel"])
        messages = self.get("messages")
        self.c.patch(self.path + "avatar", json=LOOK).raise_for_status()
        after = self.get("state")
        avatar = after["character"].pop("avatar_config")
        before["character"].pop("avatar_config")
        self.assertEqual(before, after)
        self.assertEqual(self.get("messages"), messages)
        self.assertEqual(avatar["other_mod"], {"keep": 1})
        self.assertEqual(avatar["body_type"], "feminine")
        self.assertEqual(avatar["pixel"], PIXEL)
        self.assertIsNone(self.c.get(original_path+"state").json()["character"]["avatar_config"]["pixel"])
        self.turn()
        self.assertEqual(self.get("state")["character"]["avatar_config"], avatar)
        self.c.patch(self.path + "avatar", json={"pixel": dict(PIXEL, face=4)}).raise_for_status()
        self.turn()
        self.post("rollback", target_turn=2).raise_for_status()
        self.assertEqual(self.get("state")["character"]["avatar_config"], avatar)
        self.post("rollback", target_turn=1).raise_for_status()
        self.assertIsNone(self.get("state")["character"]["avatar_config"]["pixel"])

    def test_create_gm_preset_and_invalid_edit(self):
        self.create(character={"avatar_config": LOOK})
        self.assertEqual(self.get("state")["character"]["avatar_config"]["pixel"], PIXEL)
        self.c.patch(self.path + "gm-state", json={"avatar_config": dict(LOOK, hair_style="braid")}).raise_for_status()
        current = self.get("state")
        self.assertEqual(current["character"]["avatar_config"]["hair_style"], "braid")
        self.assertEqual(current["character"]["avatar_config"]["pixel"], PIXEL)
        preset = {"name": "套装", "payload": {"avatarConfig": LOOK}}
        self.c.post("/api/saves/character-presets", json=preset).raise_for_status()
        self.assertEqual(self.c.get("/api/saves/character-presets").json()[0]["payload"], preset["payload"])
        for invalid in [{"bg": 8}, {"mantle": -1}, {"face": 42}, {"cape": "invalid"}]:
            r = self.c.patch(self.path + "avatar", json={"pixel": {**PIXEL, **invalid}})
            self.assertEqual(r.status_code, 422)
        self.assertEqual(self.get("state"), current)
        self.assertEqual(self.c.patch("/api/saves/999999/avatar", json=LOOK).status_code, 404)


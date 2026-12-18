from unittest.mock import patch
from test_stability import GameCase
from app.db import db_session
from app.services.npc_mind import read_mind, apply_social


class Lives(GameCase):
    def test_growth_and_preset(self):
        self.create(initial_npcs=[{"name": "南", "power_desc": "21级"}])
        page = self.get("living")
        self.assertEqual(page["settings"], page["presets"]["真实大陆"])
        with db_session() as c, patch("app.services.dice.die", return_value=19):
            c.execute("UPDATE npcs SET is_favorite=1,power_desc='21级' WHERE save_id=?", (self.sid,))
            apply_social(c, self.sid, [], day_delta=90, date="斗罗历2637年9月", turn=1)
            life = read_mind(c.execute("SELECT * FROM npcs WHERE save_id=?", (self.sid,)).fetchone()).life
            self.assertEqual(life["level"], 22)
        view = self.get("living")
        self.assertNotIn("funds", str({k: v for k, v in view.items() if k != "groups"}))
        self.assertTrue(all("life" not in person for person in view["people"]))
        self.assertEqual(
            self.post(
                "living?expected=" + str(page["revision"]), op="settings", settings=page["settings"]
            ).status_code,
            409,
        )
        rev = self.get("living")["revision"]
        r = self.post("living?expected=" + str(rev), op="settings", settings=page["presets"]["主角传奇"])
        self.assertFalse(r.json()["settings"]["允许死亡"])

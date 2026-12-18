from app import db
from test_stability import GameCase


class Reading(GameCase):
    def test_unloaded_search_chapter_and_isolation(self):
        with db.db_session() as c:
            for n in range(1,51):
                for role in ("user", "assistant"):
                    c.execute("""INSERT INTO messages(save_id,turn_index,role,content,cot_log)
                                 VALUES(?,?,?,?,?)""", (self.sid,n,role, f"{role}第{n}回合", "hidden"))
        self.assertEqual(len(self.get("reading")["chapters"]),3)
        self.assertEqual(self.get("reading?chapter=2")["items"][0]["turn"],40)
        self.assertEqual(len(self.get("reading?offset=30")["items"]),20)
        self.assertEqual(self.get("reading?q=user第1回合")["items"][0]["turn"],1)
        self.assertEqual(self.get("reading?q=%232")["items"][0]["turn"],2)
        self.assertFalse(self.get("reading?q=hidden")["items"])
        self.assertNotIn("hidden",str(self.get("reading/1")))
        self.create()
        self.assertFalse(self.get("reading")["items"])

    def test_favorites_survive_export_and_are_removed_on_rollback(self):
        self.turn()
        mid = self.turn()
        url = self.path + f"reading/{mid}/favorite"
        self.assertEqual(self.c.put(url,json={"text":"other"}).status_code,409)
        self.c.put(url,json={"text":"Body"}).raise_for_status()
        archive = self.c.get(f"/api/campaigns/{self.sid}/export")
        copy = self.c.post("/api/campaigns/import", content=archive.content)
        copy.raise_for_status()
        self.assertEqual(self.get("reading?favorites=true")["items"][0]["excerpt"],"Body")
        self.post("rollback",target_turn=1).raise_for_status()
        self.assertFalse(self.get("reading?favorites=true")["items"])
        self.path = f"/api/saves/{copy.json()['id']}/"
        self.assertEqual(self.get("reading/2")["favorite_text"],"Body")
        self.assertEqual(self.c.put(self.path+f"reading/{mid}/favorite",json={"text":""}).status_code,404)

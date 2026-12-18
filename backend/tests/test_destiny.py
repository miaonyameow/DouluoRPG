from app import db
from test_stability import GameCase


class Destiny(GameCase):
    def tree(self):
        return self.c.get("/api/destiny").json()

    def anchor(self, turn, revision=None):
        data = self.tree()["paths"][0]
        return self.c.post(f"/api/destiny/saves/{self.sid}/anchors",json={
            "title":"岔路", "turn":turn, "revision":data["revision"] if revision is None else revision})

    def fork(self, aid, name="另一条路"):
        return self.c.post(f"/api/destiny/anchors/{aid}/fork",json={"name":name, "cover":"月","note":"试探"})

    def test_historical_anchor_survives_pruning_and_branching(self):
        self.turn()
        self.turn()
        original = self.c.get(f"/api/campaigns/{self.sid}/export").content
        aid = self.anchor(1).json()["id"]
        self.assertEqual(self.c.get(f"/api/campaigns/{self.sid}/export").content, original)
        for _ in range(15):
            self.turn()
        self.assertEqual(self.anchor(1).status_code,409)
        a = self.fork(aid)
        self.assertEqual(a.status_code,201,a.text)
        b = self.fork(aid,"留在故乡").json()
        self.assertNotEqual(a.json()["id"], b["id"])
        self.path = f"/api/saves/{a.json()['id']}/"
        self.assertEqual(self.stats()[:3], (1,10,2))
        self.turn()
        self.assertEqual(self.stats()[:3], (2,20,4))
        self.assertEqual([p["current_turn"] for p in self.tree()["paths"]], [17,2,1])
        self.assertEqual(self.tree()["paths"][1]["cover"], "月")
        self.c.delete(f"/api/saves/{self.sid}").raise_for_status()
        self.assertIsNone(self.tree()["anchors"][0]["source_id"])
        self.fork(aid).raise_for_status()
        self.c.delete(f"/api/destiny/anchors/{aid}").raise_for_status()
        self.assertEqual(self.fork(aid).status_code,404)
        self.assertTrue(all(p["anchor_id"] is None for p in self.tree()["paths"]))
        self.assertEqual(self.stats()[:3], (2,20,4))
        with db.db_session() as c:
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_stale_pending_and_empty_opening(self):
        revision = self.tree()["paths"][0]["revision"]
        aid = self.anchor(0).json()["id"]
        mid = self.stream()
        self.assertEqual(self.anchor(1).status_code,409)
        self.finish(mid)
        self.assertEqual(self.anchor(1,revision).status_code,409)
        self.assertEqual(self.fork(aid).json()["current_turn"],0)
        self.assertEqual(self.fork(aid,"  ").status_code,422)
        self.assertEqual(len(self.tree()["paths"]),2)

    def test_anchor_export_reimport_excludes_private_controls(self):
        self.create(era="douluo_2",initial_npcs=[dict(name="隐名旅人", known_by_player=False)])
        self.turn()
        path = self.tree()["paths"][-1]
        r = self.anchor(1,path["revision"])
        self.assertEqual(r.status_code,201,r.text)
        aid = r.json()["id"]
        self.assertNotIn("隐名旅人",str(self.tree()))
        raw = self.c.get(f"/api/destiny/anchors/{aid}/export").content
        self.assertNotIn(b"api_profiles",raw)
        self.c.post("/api/campaigns/import",content=raw).raise_for_status()
        self.assertEqual(len(self.tree()["anchors"]),1)

"""Run separately with python -m unittest discover -s tests -p soak_campaign.py."""
import time

from app import db
from test_stability import GameCase


class ThousandTurns(GameCase):
    def test_long_campaign(self):
        start = time.monotonic()
        for turn in range(1, 1001):
            self.turn()
            if turn % 100 == 0:
                print(f"{turn} turns in {time.monotonic() - start:.1f}s", flush=True)

        self.assertEqual(self.stats()[:3], (1000, 10000, 2000))
        self.assertEqual(self.c.get("/api/campaigns/pending").json(), [])
        files = list((db.DB_PATH.parent / "backups").glob("*.json"))
        self.assertEqual(len(files), 3)
        latest = max(files, key=lambda file: file.stat().st_mtime_ns)
        result = self.c.post("/api/campaigns/import", content=latest.read_bytes())
        self.assertEqual(result.status_code, 201, result.text)
        self.path = f"/api/saves/{result.json()['id']}/"
        self.assertEqual(self.stats()[:3], (1000, 10000, 2000))
        self.assertEqual(self.post("rollback", target_turn=985).status_code, 409)
        self.post("rollback", target_turn=986).raise_for_status()
        self.turn()
        self.assertEqual(self.stats()[:3], (987, 9870, 1974))
        self.assertEqual(self.c.get(f"/api/saves/{self.sid}").json()["current_turn"], 1000)
        with db.db_session() as con:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])

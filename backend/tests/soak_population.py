"""Optional integration soak from the project root with the backend Python environment."""

import unittest, time
from random import Random
from unittest.mock import patch
from test_stability import GameCase
from app.db import db_session
from app.services import dice
from app.services.world_clock import ordinal


class Population(GameCase):
    def test_world(self):
        start = time.monotonic()
        self.create(
            current_date="斗罗历12650年1月1日",
            current_location="青石城",
            era="douluo_2",
            start_year=12650,
            character=dict(profile=dict(age=12, birth_year=12638)),
            initial_npcs=[
                dict(
                    name=f"云舟{i:03}",
                    power_desc="21级",
                    affinity=25 if i < 150 else 0,
                    known_by_player=i < 225,
                )
                for i in range(300)
            ],
        )
        with db_session() as con:
            con.execute("UPDATE npcs SET is_favorite=(name<'云舟075') WHERE save_id=?", (self.sid,))
        p = self.get("living")
        settings = dict(p["settings"], 世界脉冲=False, 重要消息暂停=False)

        def change(**kw):
            result = self.post(f"living?expected={p['revision']}", **kw)
            result.raise_for_status()
            return result.json()

        p = change(op="settings", settings=settings)
        end = ordinal("斗罗历12680年1月1日")
        t = 0
        rng = Random(20261218)
        with patch.object(dice, "die", lambda sides=20: rng.randint(1, sides)):
            while ordinal(p["date"]) < end:
                days = end - ordinal(p["date"])
                self.assertEqual(len(p["people"]), 225)
                self.assertNotIn("云舟299", str(p))
                if t % 12 == 0:
                    p = change(op="send", name="云舟001", text=f"来信{t}")
                if t % 12 == 0 and days >= 2:
                    action = p["groups"][(t // 12) % 3]["action"]
                else:
                    action = f"【生活计划】｜{min(days, 90)}｜课休修休课休休"
                t += 1
                before = ordinal(p["date"])
                self.finish(self.stream(content=action))
                p = self.get("living")
                self.assertTrue(before < ordinal(p["date"]) <= end)
                if t % 25 == 0:
                    print(
                        t,
                        p["date"],
                        len(p["log"]),
                        len(p["civic"]),
                        round(time.monotonic() - start, 1),
                        flush=True,
                    )
        self.assertEqual(p["date"], "斗罗历12680年1月1日")
        self.assertTrue(any(e["kind"] == "来信" for e in p["log"]))
        self.assertEqual(self.get("state")["character"]["profile"]["age"], 42)
        self.assertTrue(p["past"])
        self.assertTrue(p["cases"])
        self.assertTrue(p["civic"])
        data = self.c.get(f"/api/campaigns/{self.sid}/export").content
        r = self.c.post("/api/campaigns/import", content=data, headers={"Content-Type": "application/json"})
        self.assertEqual(r.status_code, 201, r.text[:200])
        copy = self.c.get(f"/api/saves/{r.json()['id']}/living").json()
        for k in [
            "date",
            "people",
            "moments",
            "groups",
            "log",
            "civic",
            "settings",
            "past",
            "cases",
            "relics",
            "incidents",
        ]:
            self.assertEqual(copy[k], p[k], k)
        with db_session() as con:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertFalse(con.execute("PRAGMA foreign_key_check").fetchall())
        print(
            "30 years, 300 NPCs, 225 known, 75 hidden, turns",
            t,
            "archive bytes",
            len(data),
            "roundtrip and integrity OK",
            flush=True,
        )


if __name__ == "__main__":
    unittest.main()

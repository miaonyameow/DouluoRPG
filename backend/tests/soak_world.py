"""Exercise real settlement, scheduling and anchor isolation in a disposable SQLite database."""

from test_stability import GameCase
from app.services.world_clock import ordinal


class WorldSoak(GameCase):
    def test_branches(self):
        self.create(current_date="斗罗历2637年6月30日", initial_npcs=[{"name": "云舟"}])
        self.finish(self.stream(content="【生活计划】｜7｜课休修修修休体"))
        original = self.get("living")
        r = self.c.post(
            f"/api/destiny/saves/{self.sid}/anchors",
            json={"title": "离别", "turn": 1, "revision": original["revision"]},
        )
        r.raise_for_status()
        aid = r.json()["id"]
        paths = {}
        from app.db import db_session
        from app.services import living
        from app.services.incidents import create

        for i in range(100):
            r = self.c.post(
                f"/api/destiny/anchors/{aid}/fork", json={"name": f"岔路{i}", "cover": "月", "note": "远游"}
            )
            r.raise_for_status()
            url = f"/api/saves/{r.json()['id']}/living"
            page = self.c.get(url).json()
            self.assertEqual(page["moments"], original["moments"])
            self.assertFalse(page["promises"])
            paths[url] = f"远行{i}"
            self.c.post(
                f"{url}?expected={page['revision']}",
                json=dict(op="promise", name="云舟", days=i + 1, text=paths[url]),
            ).raise_for_status()
            child = r.json()["id"]
            with db_session() as c:
                d = living.load(c, child)
                create(d, 1, "断桥", "分支" + str(i))
                living.save(c, child, d)
                c.execute("UPDATE npcs SET affinity=? WHERE save_id=? AND name='云舟'", (i, child))
        self.assertEqual(len(paths), 100)
        for i, (url, text) in enumerate(paths.items()):
            self.assertEqual(self.c.get(url).json()["incidents"][0]["title"], "分支" + str(i) + " · 断桥")
            self.assertEqual(self.c.get(url.replace("/living", "/state")).json()["npcs"][0]["affinity"], i)
            self.assertEqual([x["text"] for x in self.c.get(url).json()["promises"]], [text])
        self.assertFalse(self.get("living")["promises"])
        print(
            "100 independent forks, distinct affinities, event windows and promises, original unchanged",
            flush=True,
        )

    def test_thousand_scheduled_days(self):
        self.create(
            current_date="斗罗历12650年1月1日",
            era="douluo_2",
            character={"douluo_state": {"soul_power": 12, "innate_soul_power": 7}},
        )
        page = self.get("living")
        opts = dict(page["settings"], 世界脉冲=False)
        self.post(f"living?expected={page['revision']}", op="settings", settings=opts).raise_for_status()
        start = ordinal(page["date"])
        days = turns = 0
        while days < 1000:
            n = min(30, 1000 - days)
            mid = self.stream(content=page["resume"] or f"【生活计划】｜{n}｜修课技修体修休")
            self.finish(mid)
            turns += 1
            page = self.get("living")
            new = ordinal(page["date"]) - start
            self.assertTrue(days < new <= days + n)
            days = new
            self.assertTrue(0 <= self.get("growth")["fatigue"] <= 100)
        self.assertEqual(days, 1000)
        self.assertLessEqual(turns, 300)
        print(
            f"{days} scheduled days, {turns} submitted turns, reduction vs one per day {100 - turns / 10:.1f}%",
            flush=True,
        )

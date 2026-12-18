from unittest.mock import AsyncMock, patch

from app.routers import chat
from app.services import checks, dice
from test_stability import GameCase


class GrowthStability(GameCase):
    def test_disconnect_before_narration_and_branch(self):
        async def cut(*a, **kw):
            yield "finish", "length"

        plan = {"stat": "敏捷", "dc": 12, "edge": 0, "modifier": 0, "hidden": False, "reason": ""}
        with (
            patch.object(checks, "judge", AsyncMock(return_value=plan)) as judge,
            patch.object(dice, "die", side_effect=[15]),
        ):
            with patch.object(chat, "stream_chat_events", cut):
                self.assertIn('"error"', self.post("turn/stream", content="突围").text)
            self.finish(self.stream(content="突围"))
            judge.assert_awaited_once()
        self.assertIn("[15]", self.get("growth")["history"][0]["text"])
        self.finish(self.stream(content="静心修炼"))
        version = self.get("growth")["revision"]
        anchor = self.c.post(
            f"/api/destiny/saves/{self.sid}/anchors", json={"title": "a", "turn": 2, "revision": version}
        ).json()
        fork = self.c.post(f"/api/destiny/anchors/{anchor['id']}/fork", json={"name": "b"}).json()
        other = self.c.get("/api/saves/" + str(fork["id"]) + "/growth").json()
        self.assertEqual(other["history"], self.get("growth")["history"])
        self.assertEqual(other["fatigue"], 2)

    def test_banked_progress_only_once(self):
        self.create(
            character={
                "douluo_state": {
                    "soul_power": 10,
                    "martial_souls": [{"name": "云"}],
                    "cultivation_progress": 100,
                    "overflow_progress": 23,
                }
            }
        )
        with patch.object(dice, "die", return_value=20):
            for title in ("追踪", "狩猎", "吸收"):
                card = next(c for c in self.get("growth")["cards"] if c["title"].startswith(title))
                self.finish(self.stream(content=card["action"]))
        ds = self.get("state")["character"]["douluo_state"]
        self.assertEqual(
            (ds["soul_power"], ds["cultivation_progress"], ds["overflow_progress"]), (11, 23, 0)
        )

    def test_twentieth_opportunity(self):
        self.create(character={"douluo_state": {"growth": {"dry": 19}}})
        with patch.object(dice, "die", side_effect=[2, 100]):
            self.finish(self.stream(content="【成长】精神冥想 · 7天"))
        self.assertIn("顿悟", str(self.get("messages")[-1]["journal"]))
        self.assertEqual(self.get("state")["character"]["douluo_state"]["growth"]["dry"], 0)

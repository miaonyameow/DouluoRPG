import json
from unittest.mock import AsyncMock, patch

from app.db import db_session
from app.schemas.character import StateClerkOutput
from app.services import checks, dice, settlement
from test_stability import GameCase


class Checks(GameCase):
    def test_planned_and_rewrite(self):
        out = StateClerkOutput(
            choices=["跃过溪流"],
            checks=[{"stat": "敏捷", "dc": 45, "modifier": 10, "reason": "水急", "hidden": False}],
        )
        with patch.object(settlement, "run_state_clerk", AsyncMock(return_value=out)):
            self.turn()
        with (
            patch.object(checks, "judge", side_effect=AssertionError),
            patch.object(dice, "die", return_value=2),
        ):
            mid = self.stream(content="跃过溪流")
            self.finish(mid)
            self.assertEqual(self.stats()[1], 0)
        with patch.object(dice, "die", side_effect=AssertionError):
            self.finish(self.stream("rewrite/stream", message_id=mid))
        self.assertIn("DC 30", self.get("messages")[-1]["journal"][0])

    def test_free_secret(self):
        with patch.object(
            checks, "chat_completion", AsyncMock(return_value='{"stat":"力量","hidden":true}')
        ) as judge:
            self.turn()
            self.finish(self.stream(content="我尝试强行撞开门"))
            judge.assert_awaited_once()
        self.assertNotIn("天命骰", str(self.get("messages")))
        with db_session() as conn:
            result = json.loads(
                conn.execute("SELECT check_json FROM messages ORDER BY id DESC").fetchone()[0]
            )
        self.assertEqual(result["stat"], "力量")

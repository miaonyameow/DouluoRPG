from unittest.mock import patch

from app.schemas.character import StateClerkOutput
from app.schemas.game import QuestItem
from app.services import settlement
from app.services.settlement_rules import merge_quests, turn_choices
from test_stability import GameCase


class SettlementTests(GameCase):
    def test_failed_scene_update_rolls_back_and_releases_guard(self):
        mid = self.stream()
        before = self.stats()
        with patch.object(settlement, "update_npcs", side_effect=RuntimeError("interrupted")):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                self.finish(mid)
        self.assertFalse(settlement.is_settling(self.sid))
        self.assertEqual(self.stats(), before)
        self.assertEqual(self.get("messages")[-1]["state_status"], "pending")
        self.finish(mid)
        self.finish(mid)
        self.assertEqual(self.stats(), (1, 10, 2, 1))

    def test_quest_limits_and_single_fast_forward(self):
        main = QuestItem(id="main", title="主线一", type="main", status="active")
        out = StateClerkOutput(quests_remove=["main"], quests_upsert=[
            {"title": f"任务{i}", "type": "main" if i<4 else "side"} for i in range(11)
        ])
        warnings = []
        result = merge_quests([main], out, warnings)
        self.assertEqual([q["title"] for q in result], [f"任务{i}" for i in (1,2,3,6,7,8,9,10)])
        self.assertIn("主线一", warnings[0])
        self.assertIn("主线一", turn_choices([], [main])[-1])
        self.assertEqual(turn_choices([" a ","b","c","d","快进一","快进二"],[]), ["a","b","c","⏩ 快进一"])

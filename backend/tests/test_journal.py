from app.services.turn_journal import journal
from app.schemas.game import SaveFullStateResponse
from test_stability import GameCase


class JournalTests(GameCase):
    def test_receipt_is_persistent_and_not_repeated(self):
        mid = self.turn()
        receipt = self.get("messages")[-1]["journal"]
        self.assertIn("行囊 · 金魂币 0 → 10", receipt)
        self.assertEqual(receipt, self.post("turn/settle", message_id=mid).json()["journal"])
        self.turn()
        self.post("rollback", target_turn=1).raise_for_status()
        self.assertEqual(receipt, self.get("messages/page")["messages"][-1]["journal"])

    def test_only_visible_diffs(self):
        self.create(era="douluo_2",initial_npcs=[dict(name="隐名旅人", known_by_player=False)])
        before = SaveFullStateResponse.model_validate(self.get("state"))
        after = before.model_copy(deep=True)
        npc = after.npcs[0]
        npc.relationship = "暗中跟踪"
        npc.affinity += 1
        self.assertEqual(journal(before, after), [])
        npc.known_by_player = True
        after.character.douluo_state.cultivation_progress = 12
        entries = journal(before, after)
        self.assertIn("成长 · 修炼 0% → 12%", entries)
        self.assertIn("人物 · 结识" + npc.name, entries)
        self.assertNotIn("暗中跟踪", str(entries))

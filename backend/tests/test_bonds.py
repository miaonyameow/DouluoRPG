from test_stability import GameCase
from app.db import db_session
from app.services.npc_mind import apply_social


class Bonds(GameCase):
    def test_evidence_and_graph(self):
        self.create(
            initial_npcs=[{"name": "小竹"}, {"name": "小芸"}, {"name": "密使", "known_by_player": False}]
        )
        quote = "小竹带着小芸解围"
        event = dict(
            name="小竹",
            kind="witnessed",
            bond={"信任": 20, "敬重": -8},
            evidence=quote,
            tie={"target": "小芸", "relation": "妹妹"},
        )
        with db_session() as c:
            apply_social(
                c,
                self.sid,
                [event, event, dict(event, name="小芸", evidence="小芸藏信")],
                day_delta=0,
                date="斗罗历2637年3月",
                turn=1,
                narrative=quote,
            )
        data = self.get("living")["people"]
        self.assertEqual(len(data), 2)
        self.assertEqual(data[0]["links"], {"小芸": "妹妹"})
        self.assertEqual(len(data[0]["events"]), 1)
        self.assertIn("愿意托付", data[0]["mood"])
        self.assertFalse(data[1]["events"])

from app.services.attributes import pressure
from test_stability import GameCase


class Attributes(GameCase):
    def test_equipment(self):
        self.create(
            character={
                "categorized_inventory": {
                    "equipment": [{"name": "力量腰带"}, {"name": "战靴", "effect": "力量"}]
                }
            }
        )
        stats = self.get("growth")["stats"]
        self.assertEqual(len(stats), 6)
        self.assertIn("装备+2", stats["力量"]["sources"])
        self.assertEqual(stats["力量"]["bonus"], 1)
        self.assertEqual([pressure(32, v) for v in (32, 48, 95, 1, 0)], [0, -2, -6, 6, 0])

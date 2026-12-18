from test_stability import GameCase
from app.services.conflict import risky
from unittest.mock import patch


class Battle(GameCase):
    def test_rescue_and_rewind(self):
        with patch("app.services.dice.die", return_value=18):
            for n in (1, 2, 3):
                self.finish(self.stream(content="掩护同伴撤离"))
                self.assertEqual(self.get("living")["battle"].get("rescue", 0), n % 3)
        self.post("rollback", target_turn=2).raise_for_status()
        self.assertEqual(self.get("living")["battle"]["rescue"], 2)

    def test_context(self):
        self.assertTrue(risky("把杯子放在桌上", "潜入敌营"))
        self.assertTrue(risky("将茶水换成早已备好的那一杯", ""))
        self.assertFalse(risky("读一本书", "在教室"))

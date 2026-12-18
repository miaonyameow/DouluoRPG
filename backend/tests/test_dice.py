from unittest import TestCase
from unittest.mock import patch

from app.db import db_session
from app.services import dice
from app.services.revision import revision
from test_stability import GameCase


class Dice(TestCase):
    def test_degrees_and_naturals(self):
        self.assertEqual(
            [dice.grade(10, d, 10) for d in (-10, -9, -5, -4, -1, 0, 4, 5, 9, 10)],
            [0, 1, 1, 2, 2, 3, 3, 4, 4, 5],
        )
        self.assertEqual(dice.grade(20, 0, 30), 1)
        self.assertEqual(dice.grade(1, 10, 10), 2)
        for s in [4, 6, 8, 10, 12, 20, 100]:
            self.assertIn(dice.die(s), range(1, s + 1))

    def test_edges(self):
        with patch.object(dice, "die", side_effect=[4, 19, 7, 13, 11]):
            a, b, c = [
                dice.roll("精神", 15, {"属性": 3}, advantage=x, disadvantage=y)
                for x, y in [(1, 0), (0, 1), (1, 1)]
            ]
        self.assertEqual([a["face"], b["face"], c["faces"]], [19, 7, [11]])
        self.assertEqual(dice.public(dict(a, hidden=True)), [])


class Reservation(GameCase):
    def test_retry(self):
        with db_session() as conn:
            version = revision(conn, self.sid)
        a = dice.reserve(self.sid, version, 1, "action", lambda: dice.roll("体魄", 12, {}))
        self.assertEqual(dice.reserve(self.sid, version, 1, "action", self.fail), a)

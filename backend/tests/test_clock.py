import unittest
from app.services.world_clock import advance, ordinal
from app.services.world_simulator import _advance_date_label
from app.services.living import deliver, enqueue


class Clock(unittest.TestCase):
    def test_consistency(self):
        for y in (2637, 12650, 22652):
            for m in range(1, 13):
                start = f"斗罗历{y}年{m}月1日"
                for days in [1, 28, 29, 30, 31, 365, 730]:
                    end = advance(start, days)
                    self.assertEqual(ordinal(end) - ordinal(start), days)
                    self.assertEqual(_advance_date_label(start, days)[0], end)
        self.assertEqual(advance("斗罗历12650年7月31日", 1), "斗罗历12650年8月1日")

    def test_queue(self):
        d = dict(queue=[], log=[])
        for i in (7, 3, 3):
            enqueue(d, i, "信件", "a")
        self.assertEqual([e["id"] for e in deliver(d, 4)], [2, 3])
        self.assertFalse(deliver(d, 4))
        self.assertEqual(len(deliver(d, 20)), 1)

from test_stability import GameCase
from app.db import db_session
from app.services.world_news import distribute
from app.schemas.game import RumorItem


class Gazette(GameCase):
    def test_delayed_and_conflicting(self):
        self.create(current_location="甲城", current_date="斗罗历2637年2月28日")
        reports = [
            RumorItem(title="渡口", content=word * 60, location="乙城", source=word)
            for word in ("开", "关")
        ]
        with db_session() as c:
            distribute(c, self.sid, reports, [])
        self.assertFalse(self.get("living")["paper"])
        for day in (1, 2, 3):
            with db_session() as c:
                c.execute(
                    'UPDATE saves SET "current_date"=? WHERE id=?', (f"斗罗历2637年3月{day}日", self.sid)
                )
                distribute(c, self.sid, [], [])
            page = self.get("living")["paper"]
            self.assertEqual(len(page), 2 if day == 3 else 0)
        self.assertTrue(all(x["disputed"] and "转述有缺" in x["text"] for x in page))

import hashlib
import json
from unittest.mock import patch

from app import db
from app.services import save_archive, settlement_followup
from app.services.save_archive import automatic_backup, dump
from test_stability import GameCase


class Campaigns(GameCase):
    def export(self):
        res = self.c.get(f"/api/campaigns/{self.sid}/export")
        self.assertEqual(res.status_code, 200)
        return res.content

    def upload(self, raw):
        return self.c.post("/api/campaigns/import", content=raw, headers={"Content-Type": "application/json"})

    def test_isolated_copy_including_rewind(self):
        self.create(era="douluo_2", enabled_mods=[])
        original = self.path
        with db.db_session() as con:
            con.execute("UPDATE api_profiles SET api_key='SECRET_KEY_123'")
        self.turn()
        self.turn()
        before = self.stats()
        raw = self.export()
        self.assertNotIn(b"SECRET_KEY_123", raw)
        copy = self.upload(raw)
        self.assertEqual(copy.status_code, 201, copy.text)
        self.assertNotEqual(copy.json()["id"], self.sid)
        self.path = f"/api/saves/{copy.json()['id']}/"
        self.assertEqual(self.stats(), before)
        self.post("rollback", target_turn=1).raise_for_status()
        self.assertEqual(self.stats()[:3], (1, 10, 2))
        self.turn()
        self.assertEqual(self.stats(), before)
        self.path = original
        self.assertEqual(self.stats(), before)
        self.assertEqual(self.export(), raw)
        with db.db_session() as con:
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_reject_corruption_and_foreign_rows(self):
        self.turn()
        raw = self.export()
        for mutate in ("checksum", "row", "snapshot", "late"):
            archive = json.loads(raw)
            data = archive["data"]
            if mutate == "row":
                data["characters"][0]["save_id"] = self.sid
            if mutate == "snapshot":
                data["messages"][0]["state_snapshot_json"] = '{"_v":2,"z":"invalid"}'
            if mutate == "late":
                data["save"]["era"] = "unsupported"
            archive["sha256"] = hashlib.sha256(dump(data)).hexdigest() if mutate != "checksum" else "bad"
            self.assertEqual(self.upload(dump(archive)).status_code, 422, mutate)
        with patch.object(save_archive, "MAX_EXPANDED", 16):
            self.assertEqual(self.upload(raw).status_code, 422)
        self.assertEqual(len(self.c.get("/api/saves").json()), 1)
        self.assertEqual(self.export(), raw)

    def test_rotating_backup_and_opening_restore(self):
        self.finish(self.stream("opening/stream", opening_pitch="Start"))
        for index in range(1, 5):
            automatic_backup(self.sid, index * 20)
        files = list((db.DB_PATH.parent / "backups").glob("*"))
        self.assertEqual(len(files), 3)
        result = self.upload(files[0].read_bytes())
        self.assertEqual(result.status_code, 201, result.text)
        self.path = f"/api/saves/{result.json()['id']}/"
        self.finish(self.stream("rewrite/stream", message_id=self.get("messages")[-1]["id"]))
        self.assertEqual(self.stats()[:2], (1, 10))

    def pending(self):
        return self.c.get("/api/campaigns/pending").json()

    def interrupt(self, target):
        for _ in range(3):
            self.turn()
        with self.assertLogs(settlement_followup.logger, level="ERROR"), patch.object(
                settlement_followup, target, side_effect=RuntimeError("offline")):
            mid = self.turn()
        self.assertEqual(self.pending()[0]["message_id"], mid)
        return f"/api/campaigns/{self.sid}/resume/{mid}"

    def test_retry_before_world_write_then_no_duplicate(self):
        url = self.interrupt("run_world_pulse")
        self.assertEqual(self.pending()[0]["stage"], "pulse")
        self.assertEqual(self.c.get(f"/api/campaigns/{self.sid}/export").status_code, 409)
        self.c.post(url).raise_for_status()
        self.assertEqual(self.pending(), [])
        self.assertEqual(self.c.post(url).status_code, 409)
        self.assertEqual(self.stats()[:3], (4, 40, 8))

    def test_snapshot_retry_after_world_write_skips_pulse(self):
        url = self.interrupt("build_full_state_snapshot")
        self.assertEqual(self.pending()[0]["stage"], "snapshot")
        with patch.object(settlement_followup, "run_world_pulse") as pulse:
            self.c.post(url).raise_for_status()
            pulse.assert_not_called()
        self.assertEqual(self.pending(), [])

    def test_rewind_invalidates_job(self):
        url = self.interrupt("run_world_pulse")
        self.post("rollback", target_turn=2).raise_for_status()
        self.assertEqual(self.pending(), [])
        self.assertEqual(self.c.post(url).status_code, 409)

    def test_divine_pulse_crash_after_write_can_refresh_snapshot(self):
        self.create(era="douluo_2")
        url = self.interrupt("build_full_state_snapshot")
        self.assertEqual(self.pending()[0]["stage"], "snapshot")
        self.c.post(url).raise_for_status()
        self.assertEqual(self.pending(), [])

    def test_compaction_retry_keeps_the_first_six_turns(self):
        for _ in range(6):
            self.turn()
        with self.assertLogs(settlement_followup.logger, level="ERROR"), patch.object(
                settlement_followup, "compact_stm_to_ltm", side_effect=RuntimeError("offline")):
            mid = self.turn()
        self.assertEqual(self.pending()[0]["stage"], "compact")
        self.assertEqual(len(self.get("memories")), 7)
        self.c.post(f"/api/campaigns/{self.sid}/resume/{mid}").raise_for_status()
        self.assertEqual(self.stats(), (7, 70, 14, 1))
        self.assertEqual(self.pending(), [])

    def test_snapshot_only_ids_and_news_recipients(self):
        with db.db_session() as con:
            npc = con.execute("INSERT INTO npcs(save_id,name) VALUES(?,?)", (self.sid, "青")).lastrowid
            bf = con.execute("""INSERT INTO butterfly_logs(save_id,trigger_turn,cause,world_truth)
                                VALUES(?,0,'a','b')""", (self.sid,)).lastrowid
            queue = [{"item": {"id": f"r_bf_{bf}", "title": "old", "location": "山海镇", "content": "风闻", "source": "市集"}, "recipients": [npc],
                      "day": None, "delivered": False}]
            con.execute("UPDATE saves SET news_queue_json=? WHERE id=?", (json.dumps(queue), self.sid))
        self.turn()
        with db.db_session() as con:
            con.execute("DELETE FROM butterfly_logs WHERE save_id=?", (self.sid,))
            con.execute("UPDATE saves SET news_queue_json='[]' WHERE id=?", (self.sid,))
        self.turn()
        copy = self.upload(self.export())
        self.assertEqual(copy.status_code, 201, copy.text)
        sid = copy.json()["id"]
        with db.db_session() as con:
            later = con.execute("""INSERT INTO butterfly_logs(save_id,trigger_turn,cause,world_truth)
                                   VALUES(?,0,'later','new')""", (self.sid,)).lastrowid
        self.path = f"/api/saves/{sid}/"
        self.post("rollback", target_turn=1).raise_for_status()
        with db.db_session() as con:
            row = con.execute("SELECT news_queue_json FROM saves WHERE id=?", (sid,)).fetchone()
            item = json.loads(row[0])[0]
            new_bf = con.execute("SELECT id FROM butterfly_logs WHERE save_id=?", (sid,)).fetchone()[0]
            new_npc = con.execute("SELECT id FROM npcs WHERE save_id=? AND name='青'", (sid,)).fetchone()[0]
            self.assertTrue(bf < new_bf < later)
            self.assertNotEqual(npc, new_npc)
            self.assertEqual(item["recipients"], [new_npc])
            self.assertEqual(item["item"]["id"], f"r_bf_{new_bf}")

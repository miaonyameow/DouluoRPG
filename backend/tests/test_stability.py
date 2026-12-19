import asyncio
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.routers import chat
from app.services import settlement
from app.schemas.character import CharacterCreatePayload, StateClerkOutput
from app.services.state_validator import apply_state_patch
from app.services.turn_pipeline import TurnCheckStreamFilter


async def narrator(*args, **kwargs):
    for s in ["<turn_", "check>hidden</turn_", "check>Body."]:
        yield "content", s
    yield "finish", "stop"


async def clerk(**kwargs):
    return StateClerkOutput(gold_delta=10, stm_summary="记忆")


class GameCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for obj, key, value in [
            (db, "DB_PATH", Path(tmp.name) / "game.db"),
            (chat, "resolve_profile", lambda role: SimpleNamespace(model_name="offline")),
            (chat, "stream_chat_events", narrator),
            (settlement, "run_state_clerk", clerk),
        ]:
            mock = patch.object(obj, key, value)
            mock.start()
            self.addCleanup(mock.stop)
        env = patch.dict("os.environ", {"DOULUO_MODS_DIR": str(Path(tmp.name) / "mods")})
        env.start()
        self.addCleanup(env.stop)
        client = TestClient(app)
        self.c = client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        self.create()

    def create(self, **kwargs):
        r = self.c.post("/api/saves", json={"name": "test", "enable_danmaku": False, **kwargs})
        self.assertEqual(r.status_code, 201, r.text)
        self.sid = r.json()["id"]
        self.path = f"/api/saves/{self.sid}/"

    def post(self, endpoint, **data):
        return self.c.post(self.path + endpoint, json=data)

    def get(self, endpoint):
        r = self.c.get(self.path + endpoint)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def stream(self, endpoint="turn/stream", **payload):
        r = self.post(endpoint, **(payload or {"content": "look"}))
        self.assertEqual(r.status_code, 200, r.text)
        event = json.loads(r.text.strip().splitlines()[-1][5:])
        self.assertEqual(event["type"], "done", r.text)
        self.assertEqual(event["content"], "Body.")
        return event["assistant_message_id"]

    def finish(self, mid):
        r = self.post("turn/settle", message_id=mid)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["state_status"], "done", r.text)

    def turn(self):
        mid = self.stream()
        self.finish(mid)
        return mid

    def stats(self):
        state = self.get("state")
        return (state["save"]["current_turn"], state["character"]["gold_coins"],
                len(self.get("messages")), len(self.get("memories")))


class Stability(GameCase):
    def test_hundred_turn_replay(self):
        for n in range(1, 101):
            mid = self.turn()
            if n % 5 == 0:
                self.finish(mid)
        expected = (100, 1000, 200, 16)  # 14 LTM and 2 STM
        self.assertEqual(self.stats(), expected)
        messages = self.get("messages")
        available = [m["turn_index"] for m in messages if m["role"] == "assistant" and m["can_rewrite"]]
        self.assertEqual(available, list(range(86, 101)))
        self.assertEqual(self.post("rollback", target_turn=85).status_code, 409)
        self.finish(self.stream("rewrite/stream", message_id=messages[-1]["id"]))
        self.assertEqual(self.stats(), expected)
        self.post("rollback", target_turn=86).raise_for_status()
        self.assertEqual(self.stats()[:3], (86, 860, 172))
        for _ in range(14):
            self.turn()
        self.assertEqual(self.stats(), expected)
        with db.db_session() as con:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_expired(self):
        first = self.turn()
        for _ in range(15):
            self.turn()
        before = self.stats()
        self.assertFalse(self.get("messages")[0]["has_snapshot"])
        for endpoint, params in [("rollback", {"target_turn": 0}),
                                 ("critique/apply", {"message_id": first}),
                                 ("rewrite/stream", {"message_id": first})]:
            self.assertIn(self.post(endpoint, **params).status_code, (400, 409))
            self.assertEqual(self.stats(), before)

    def test_retry(self):
        mid = self.turn()
        self.finish(mid)
        self.assertEqual(self.stats(), (1, 10, 2, 1))

    def test_late_settle(self):
        ready, release = threading.Event(), threading.Event()

        async def delayed(**kw):
            ready.set()
            await asyncio.to_thread(release.wait, 5)
            return await clerk(**kw)

        mid = self.stream()
        with patch.object(settlement, "run_state_clerk", delayed), ThreadPoolExecutor(1) as pool:
            job = pool.submit(self.post, "turn/settle", message_id=mid)
            try:
                self.assertTrue(ready.wait(3))
                self.assertEqual(self.post("turn/stream", content="next").status_code, 409)
                self.assertEqual(self.post("turn/settle", message_id=mid).status_code, 409)
                self.assertEqual(self.post("rollback", mode="before_turn", target_turn=1).status_code, 200)
            finally:
                release.set()
            self.assertEqual(job.result().status_code, 409)
        self.assertEqual(self.stats(), (0, 0, 0, 0))

    def test_opening(self):
        mid = self.stream("opening/stream", opening_pitch="start")
        self.finish(mid)
        new = self.stream("rewrite/stream", message_id=mid)
        self.finish(new)
        self.assertEqual(self.stats(), (1, 10, 1, 1))
        self.assertEqual(self.post("rollback", mode="before_turn", target_turn=1).status_code, 200)
        self.assertEqual(self.stats(), (0, 0, 0, 0))

    def test_rewrite(self):
        self.turn()
        mem = self.get("memories")[0]
        mid = self.turn()
        new = self.stream("rewrite/stream", message_id=mid, memory_patches=[{
            "memory_id": mem["id"], "action": "update", "memory_type": "STM", "summary_text": "fixed"}])
        self.finish(new)
        self.assertEqual(self.get("memories")[0]["summary_text"], "fixed")
        self.assertEqual(self.stats(), (2, 20, 4, 2))

    def test_abort_and_error(self):
        async def abort():
            response = await chat.stream_turn(self.sid, chat.TurnStreamRequest(content="see"))
            await anext(response.body_iterator)
            await response.body_iterator.aclose()

        asyncio.run(abort())
        self.assertEqual(self.stats(), (0, 0, 0, 0))
        mid = self.turn()
        self.turn()
        before = self.get("messages")

        async def empty(*a, **kw):
            yield "content", "<turn_check>" + "x"*130

        with patch.object(chat, "stream_chat_events", empty):
            self.assertIn('"error"', self.post("rewrite/stream", message_id=mid).text)
        self.assertEqual(self.get("messages"), before)
        self.assertEqual(self.stats(), (2, 20, 4, 2))

    def test_mod_and_director(self):
        self.create(era="douluo_2", current_date="斗罗历12650年")
        for _ in range(3):
            self.turn()
        before = self.get("director")
        self.assertTrue(before["outline"]["last_director_cue"])
        self.assertEqual(self.post("mods/enable", mod_id="missing").status_code, 404)
        self.turn()
        self.assertEqual(self.post("rollback", target_turn=3).status_code, 200)
        after = self.get("director")
        self.assertEqual(before["outline"]["last_director_cue"], after["outline"]["last_director_cue"])
        self.assertEqual(self.get("state")["save"]["enabled_mods"], [])

    def test_fog(self):
        self.create(pregame_butterflies=[{"world_truth": "UNSEEN", "known_by_player": False}])
        self.assertNotIn("UNSEEN", str(self.get("memories")))
        self.assertEqual(self.get("prompt-preview")["messages"][0]["content"].count("UNSEEN"), 1)
        bid = self.get("director")["butterfly_logs"][0]["id"]
        self.assertEqual(self.post(f"butterflies/{bid}/reveal").status_code, 200)
        self.assertIn("UNSEEN", str(self.get("memories")))


    def test_legacy_v1_and_isolation(self):
        self.turn()
        original = self.get("state")
        self.turn()
        with db.db_session() as con:
            con.execute("""UPDATE messages SET state_snapshot_json=?
                           WHERE role='assistant' AND turn_index=1 AND save_id=?""",
                        (json.dumps(original), self.sid))
        self.post("rollback", target_turn=1).raise_for_status()
        self.assertEqual(self.stats(), (1, 10, 2, 1))
        sid = self.sid
        self.create()
        self.turn()
        with db.db_session() as con:
            con.execute("""UPDATE messages SET state_snapshot_json=(
                SELECT state_snapshot_json FROM messages WHERE save_id=? AND role='assistant'
            ) WHERE save_id=? AND role='assistant'""", (self.sid, sid))
        self.assertEqual(self.c.post(f"/api/saves/{sid}/rollback", json={"target_turn":1}).status_code, 409)
        self.assertEqual(self.stats(), (1, 10, 2, 1))

    def test_corrupt_and_mismatched_snapshots(self):
        mid = self.turn()
        self.turn()
        for raw in ["{", '{"_v":2,"z":"xxxx"}', '{"foo":"bar"}', '{"_v":9}']:
            with db.db_session() as con:
                con.execute("UPDATE messages SET state_snapshot_json=? WHERE role='user' AND turn_index=1", (raw,))
            self.assertEqual(self.post("rewrite/stream", message_id=mid).status_code, 409)
            self.assertEqual(self.stats(), (2, 20, 4, 2))
        with db.db_session() as con:
            con.execute("""UPDATE messages SET state_snapshot_json=(
                SELECT state_snapshot_json FROM messages WHERE role='assistant' AND turn_index=2
            ) WHERE turn_index=1 AND role='assistant'""")
        self.assertEqual(self.post("rollback", target_turn=1).status_code, 409)
        self.assertEqual(self.stats(), (2, 20, 4, 2))

    def test_failed_retry_manual_and_legacy_opening(self):
        async def fail(**kwargs):
            raise ValueError("offline")

        with patch.object(settlement, "run_state_clerk", fail):
            mid = self.stream("opening/stream", opening_pitch="story")
            self.assertEqual(self.post("turn/settle", message_id=mid).json()["state_status"], "failed")
            self.assertEqual(self.post("turn/stream", content="next").status_code, 409)
        self.finish(mid)
        with db.db_session() as con:
            con.execute("UPDATE messages SET opening_snapshot_json='{}' WHERE id=?", (mid,))
        self.assertFalse(self.get("messages")[0]["can_rewrite"])
        self.assertEqual(self.post("rewrite/stream", message_id=mid).status_code, 409)
        self.assertEqual(self.stats(), (1, 10, 1, 1))
        other = self.stream()
        self.c.patch(self.path + "gm-state", json={"gold_coins": 42}).raise_for_status()
        self.assertEqual(self.post(f"turn/confirm/{other}").status_code, 200)
        self.finish(other)
        self.assertEqual(self.stats(), (2, 42, 3, 1))
        self.turn()
        self.post("rollback", target_turn=2).raise_for_status()
        self.assertEqual(self.stats(), (2, 42, 3, 1))

    def test_parallel_stream_and_cue(self):
        mid = self.turn()
        self.post("critique/apply", message_id=mid, mode="next_turn", rewrite_directive="new cue").raise_for_status()

        async def parallel():
            streams = [await chat.stream_turn(self.sid, chat.TurnStreamRequest(content=s)) for s in ("one", "two")]
            return ["".join([chunk async for chunk in response.body_iterator]) for response in streams]

        async def failed(*a, **kw):
            yield "content", "prefix"
            yield "finish", "length"

        with patch.object(chat, "stream_chat_events", failed):
            self.assertIn('"error"', self.post("rewrite/stream", message_id=mid).text)
        self.assertEqual(self.get("state")["save"]["pending_critique_directive"], "new cue")
        one, two = asyncio.run(parallel())
        self.assertIn('"done"', one)
        self.assertIn('"error"', two)
        self.assertEqual(self.get("state")["save"]["pending_critique_directive"], "")
        self.assertEqual(self.stats(), (2, 10, 4, 1))

    def test_stale_gm_and_danmaku(self):
        mid = self.stream()

        async def edit(**kwargs):
            with db.db_session() as con:
                con.execute("UPDATE characters SET gold_coins=80 WHERE save_id=?", (self.sid,))
            return await clerk(**kwargs)

        async def ambient(**kwargs):
            with db.db_session() as con:
                con.execute("UPDATE messages SET danmaku_json='[]' WHERE id=?", (mid,))
            return await clerk(**kwargs)

        with patch.object(settlement, "run_state_clerk", edit):
            self.assertEqual(self.post("turn/settle", message_id=mid).status_code, 409)
        self.assertEqual(self.stats(), (1, 80, 2, 0))
        with patch.object(settlement, "run_state_clerk", ambient):
            self.finish(mid)
        self.assertEqual(self.stats(), (1, 90, 2, 1))

    def test_stale_memory_compaction(self):
        for _ in range(6):
            self.turn()

        async def rollback(*a, **kw):
            chat.rollback_save(self.sid, chat.RollbackRequest(target_turn=3))
            return "stale"

        with patch("app.services.memory_service.chat_completion", rollback):
            self.assertEqual(self.post("turn/settle", message_id=self.stream()).status_code, 409)
        self.assertEqual(self.stats(), (3, 30, 6, 3))

    def test_stale_world_tick(self):
        self.turn()
        self.turn()

        async def rollback(*a, **kw):
            chat.rollback_save(self.sid, chat.RollbackRequest(target_turn=1))
            return json.dumps({"summary": "stale"})

        with patch("app.services.world_simulator.chat_completion", rollback):
            self.assertEqual(self.post("world-tick", advance_days=7).status_code, 409)
        self.assertEqual(self.stats(), (1, 10, 2, 1))

    def test_all_mods_and_database_restart(self):
        self.turn()
        current = self.get("state")
        db.init_db()
        self.assertEqual(self.get("state"), current)
        for mod in self.c.get("/api/mods").json():
            self.create(era="douluo_2", current_date="斗罗历12650年", enabled_mods=[mod["id"]])
            self.turn()
            state = self.get("state")
            db.init_db()
            self.assertEqual(state, self.get("state"))
            self.post("mods/disable", mod_id=mod["id"]).raise_for_status()
            self.post("rollback", target_turn=1).raise_for_status()
            self.assertEqual(self.get("state")["character"], state["character"])
            self.assertEqual(self.get("state")["save"]["enabled_mods"], [mod["id"]])
        with db.db_session() as con:
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])


class Rules(unittest.TestCase):
    def test_hidden(self):
        for tag in ["turn_check", "turn-check", "cot", " TURN_CHECK "]:
            for close in [True, False]:
                s = f"Hi<{tag}>" + "X"*13001 + "\n\nsecret" + (f"</{tag}>!" if close else "")
                f = TurnCheckStreamFilter()
                visible = "".join(f.feed(s[i:i+3]) for i in range(0, len(s), 3)) + f.flush()
                self.assertEqual(visible, "Hi!" if close else "Hi")
                self.assertIn("secret", f.cot_log)

    def test_dual_and_ringless(self):
        char = CharacterCreatePayload(douluo_state={
            "soul_power": 10, "martial_souls": [{"name": "A"}, {"name": "B"}]})
        for name in ["", "C"]:
            updated, _ = apply_state_patch(char, StateClerkOutput(
                add_rings=[{"age": 100, "martial_soul_name": name}], soul_power_delta=5))
            self.assertEqual(updated.douluo_state.soul_power, 10)
        char.douluo_state.martial_souls[0].ringless = True
        updated, _ = apply_state_patch(char, StateClerkOutput(
            add_rings=[{"age": 100, "martial_soul_name": "B"}], soul_power_delta=3))
        self.assertEqual(updated.douluo_state.soul_power, 13)
        self.assertFalse(updated.douluo_state.martial_souls[0].rings)
        self.assertEqual(len(updated.douluo_state.martial_souls[1].rings), 1)
        char.douluo_state.martial_souls[1].ringless = True
        updated, _ = apply_state_patch(char, StateClerkOutput(soul_power_delta=2))
        self.assertEqual(updated.douluo_state.soul_power, 12)

    def test_rings(self):
        for level, name, count, expected in [(1, "A", 0, 3), (10, "B", 0, 10),
                                             (10, "A", 1, 20), (10, "", 1, 20)]:
            char = CharacterCreatePayload(douluo_state={"soul_power": level, "martial_souls": [{"name":"A"}]})
            updated, _ = apply_state_patch(char, StateClerkOutput(
                add_rings=[{"age":100, "martial_soul_name":name}], soul_power_delta=99))
            self.assertEqual(len(updated.douluo_state.martial_souls[0].rings), count)
            self.assertLessEqual(updated.douluo_state.soul_power, expected)

"""Regression cases run against GameCase's disposable SQLite database."""
import asyncio
import json
import sqlite3
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from openai import AsyncOpenAI

from app import db
from app.routers import chat
from app.services import settlement, settlement_followup
from app.schemas.character import StateClerkOutput
from app.services import llm_router
from test_avatar import LOOK
from test_stability import GameCase


class SaveReliability(GameCase):
    def test_provider_eof_cannot_replace_history(self):
        mid = self.turn()
        self.turn()
        before = self.stats(), self.get("messages"), self.get("memories")

        def eof(request):
            chunk = {"id": "test", "object": "chat.completion.chunk", "created": 1, "model": "test",
                     "choices": [{"index": 0, "delta": {"content": "远处传来一声"}, "finish_reason": None}]}
            return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                  content=f"data: {json.dumps(chunk)}\n\n".encode())

        profile = llm_router.ResolvedProfile("narrator", "https://mock.invalid/v1", "fake", "test", {})
        client = AsyncOpenAI(api_key="fake", base_url=profile.base_url,
                             http_client=httpx.AsyncClient(transport=httpx.MockTransport(eof)))
        with patch.object(chat, "stream_chat_events", llm_router.stream_chat_events), \
                patch.object(llm_router, "resolve_profile", return_value=profile), \
                patch.object(llm_router, "_build_client", return_value=client):
            result = self.post("rewrite/stream", message_id=mid)
        self.assertFalse(client.is_closed())
        self.c.put("/api/config/api-profiles", json={"profiles": []}).raise_for_status()
        self.assertTrue(client.is_closed())
        self.assertIn('"error"', result.text)
        self.assertNotIn('"done"', result.text)
        self.assertEqual(before, (self.stats(), self.get("messages"), self.get("memories")))

    def test_incomplete_opening_and_turn_preserve_cues(self):
        self.c.put(self.path+"director", json={"last_director_cue": "keep"}).raise_for_status()
        for reason in ("length", "content_filter", "", "tool_calls"):
            async def fragment(*args, **kwargs):
                yield "content", "半句"
                if reason:
                    yield "finish", reason

            for route, data in [("turn/stream", {"content": "看"}), ("opening/stream", {"opening_pitch": "开局"})]:
                with self.subTest(route=route, reason=reason), patch.object(chat, "stream_chat_events", fragment):
                    result = self.post(route, **data)
                    self.assertIn('"error"', result.text)
                    self.assertNotIn('"done"', result.text)
                    self.assertEqual(self.stats(), (0, 0, 0, 0))
                    self.assertEqual(self.get("director")["outline"]["last_director_cue"], "keep")

    def test_abort_after_visible_delta_closes_provider_and_keeps_history(self):
        mid = self.turn()
        self.turn()
        before = self.get("messages")
        closed = []

        async def provider(*args, **kwargs):
            try:
                yield "content", "未完成的剧情" * 40
                yield "finish", "stop"
            finally:
                closed.append(True)

        async def cancel():
            response = await chat.stream_rewrite(self.sid, chat.CritiqueApplyRequest(message_id=mid))
            async for event in response.body_iterator:
                if '"delta"' in event:
                    await response.body_iterator.aclose()
                    break
            self.assertEqual(closed, [True])

        with patch.object(chat, "stream_chat_events", provider):
            asyncio.run(cancel())
        self.assertEqual(self.get("messages"), before)

    def test_gm_write_holds_lock_before_read(self):
        # Simulate a competing writer precisely at the read/modify boundary, without sleeps.
        load = chat.load_save_full_state
        def check_read(conn, sid):
            with db.db_session() as other:
                other.execute("PRAGMA busy_timeout=0")
                with self.assertRaisesRegex(sqlite3.OperationalError, "locked"):
                    other.execute("BEGIN IMMEDIATE")
            return load(conn, sid)

        with patch.object(chat, "load_save_full_state", check_read):
            self.c.patch(self.path+"gm-state", json={"gold_coins": 123}).raise_for_status()
        self.assertEqual(self.stats()[1], 123)

    def test_stale_gm_draft_preserves_new_avatar(self):
        draft = self.get("gm-state")
        self.c.patch(self.path+"avatar", json=LOOK).raise_for_status()
        payload = {"expected_revision": draft["revision"], "gold_coins": 123,
                   "avatar_config": draft["character"]["avatar_config"]}
        self.assertEqual(self.c.patch(self.path+"gm-state", json=payload).status_code, 409)
        fresh = self.get("gm-state")
        self.assertEqual(fresh["character"]["avatar_config"]["pixel"], LOOK["pixel"])
        self.assertEqual(fresh["character"]["gold_coins"], 0)
        result = self.c.patch(self.path+"gm-state", json={"expected_revision": fresh["revision"], "gold_coins": 123})
        result.raise_for_status()
        self.assertEqual(result.json()["character"]["avatar_config"]["pixel"], LOOK["pixel"])

    def test_sandbox_clears_cue_on_both_settings_routes(self):
        for method, route in [(self.c.put, "director"), (self.c.patch, "settings")]:
            with self.subTest(route=route):
                self.c.put(self.path+"director", json={"director_intensity": "medium",
                                                      "last_director_cue": "OLD_CUE"}).raise_for_status()
                method(self.path+route, json={"director_intensity": "sandbox"}).raise_for_status()
                self.assertEqual(self.get("director")["outline"]["last_director_cue"], "")
                self.c.put(self.path+"director", json={"last_director_cue": "OLD_CUE"}).raise_for_status()
                self.assertEqual(self.get("director")["outline"]["last_director_cue"], "")
                with db.db_session() as conn:
                    conn.execute("UPDATE director_outlines SET last_director_cue='OLD_CUE' WHERE save_id=?", (self.sid,))
                self.assertNotIn("OLD_CUE", self.get("prompt-preview")["messages"][0]["content"])

    def test_fog_remains_when_monitoring_paused(self):
        self.create(era="douluo_2", fog_of_war=True)
        watch = {"narrator_directive": "HIDDEN_CUE", "active_agents": ["HIDDEN_AGENT"], "logs": [
            {"id": "1", "tang_san_thought": "HIDDEN_LOG", "intervention_action": "HIDDEN_ACTION"},
            {"id": "2", "tang_san_thought": "VISIBLE_LOG", "revealed": True}]}
        with db.db_session() as conn:
            conn.execute("UPDATE saves SET divine_watch_json=? WHERE id=?", (json.dumps(watch), self.sid))
        for enabled in (False, True):
            result = self.c.put(self.path+"director", json={"divine_watch_enabled": enabled})
            result.raise_for_status()
            self.assertNotIn("HIDDEN_", result.text)
            self.assertIn("VISIBLE_LOG", result.text)
            self.assertNotIn("HIDDEN_", str(self.get("director")))
            self.assertIn("HIDDEN_LOG", str(self.get("director?gm_view=true")))

    def test_major_intervention_bounds_internal_request_only(self):
        summary = "纪" * 301 + "要" * 300
        mid = self.stream()
        with patch.object(settlement, "run_state_clerk", return_value=StateClerkOutput(
                stm_summary=summary, major_intervention_flag=True)), \
                patch.object(settlement_followup, "run_world_tick", wraps=settlement_followup.run_world_tick) as tick:
            self.finish(mid)
            self.finish(mid)
        tick.assert_awaited_once()
        req = tick.await_args.args[1]
        self.assertEqual((req.activity_desc, req.major_event_note), (summary[:300], summary[:500]))
        self.assertEqual(self.get("memories")[0]["summary_text"], summary)

    def test_one_character_focus_matches_inside_longer_fact(self):
        item = self.post("memories", memory_type="HEM", summary_text="寒冰剑谱", event={"always": False}).json()
        for q, expected in [("剑", True), ("冰剑", True), ("毒", False), ("刀剑", False)]:
            ids = [m["memory_id"] for m in self.get("prompt-preview?user_input="+q)["recalled"]]
            self.assertEqual(item["id"] in ids, expected, q)

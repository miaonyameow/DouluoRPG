import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from app import db
from app.services.context_recall import _note_terms, memory_sources
from app.services.llm_router import ResolvedProfile
from app.services.model_runtime import model_lifespan, model_request
from test_stability import GameCase


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_reuse_invalidation_streams_and_usage(self):
        profile = ResolvedProfile("default", "https://mock.invalid", "private-key", "model", {})
        factory = Mock(side_effect=lambda *a, **kw: SimpleNamespace(close=AsyncMock()))
        async with model_lifespan() as runtime:
            async with model_request("narrator", profile, True, factory) as (first, call):
                async with model_request("narrator", profile, True, factory) as (second, nested):
                    self.assertIs(first, second)
                    self.assertTrue(nested.reused)
                async with model_request("state_clerk", profile, False, factory) as (other, _):
                    self.assertIsNot(first, other)
                await runtime.invalidate()
                other.close.assert_awaited_once()
                first.close.assert_not_called()
                call.observe(SimpleNamespace(usage=SimpleNamespace(prompt_tokens=22, completion_tokens=9),
                    choices=[SimpleNamespace(delta=SimpleNamespace(content="private-text"), finish_reason="stop")]))
            first.close.assert_awaited_once()
            stats = runtime.stats()
            self.assertEqual(stats["calls"][0]["input_tokens"], 22)
            self.assertNotIn("private", str(stats))
            async with model_request("narrator", profile, True, factory) as (fresh, _):
                self.assertIsNot(fresh, first)
        fresh.close.assert_awaited_once()

    def test_archive_and_single_term_cache_are_isolated(self):
        row = {"memory_type":"LTM","source_json":'[{"start_turn":1,"end_turn":2,"location":"","event_date":"","summary_text":"旧剑"}]'}
        next(memory_sources(row))["summary_text"] = "changed"
        self.assertEqual(next(memory_sources(row))["summary_text"], "旧剑")
        self.assertIn("剑", _note_terms("旧剑", "剑"))
        self.assertNotIn("剑", _note_terms("旧剑"))


class ProfileTests(GameCase):
    def test_roundtrip_keep_clear_and_change_provider(self):
        path = "/api/config/api-profiles"
        item = {"role":"default","api_key":"private-key","base_url":"https://mock.invalid","model_name":"test"}
        result = self.c.put(path, json={"profiles":[item]})
        self.assertNotIn("private-key", result.text)
        item = result.json()["profiles"][0]
        self.assertTrue(item["has_api_key"])
        self.assertEqual(item["api_key"], "")
        self.c.put(path, json={"profiles":[item]}).raise_for_status()
        self.assertNotIn("private-key", self.c.get(path).text)
        item["base_url"] = "https://new.invalid"
        self.assertEqual(self.c.put(path, json={"profiles":[item]}).status_code, 400)
        with db.db_session() as conn:
            self.assertEqual(conn.execute("SELECT api_key FROM api_profiles WHERE role='default'").fetchone()[0], "private-key")
        item["clear_api_key"] = True
        result = self.c.put(path, json={"profiles":[item]})
        self.assertFalse(result.json()["profiles"][0]["has_api_key"])
        self.assertEqual(self.c.get("/api/config/model-usage").json()["calls"], [])

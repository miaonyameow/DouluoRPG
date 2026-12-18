"""Exercise SDK response parsing and retries without connecting to a model."""
import json
import unittest
from unittest.mock import patch

import httpx
from openai import APIStatusError, APITimeoutError, AsyncOpenAI

from app.services import llm_router as router


class ModelRequests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.requests = []
        self.profile = router.ResolvedProfile("narrator", "https://mock.invalid/v1", "fake", "mock", {
            "reasoning_effort": "high", "custom_extra_body": {"extra_setting": True},
        })

    async def run_model(self, handler, *, narrator=False):
        def send(request):
            self.requests.append(json.loads(request.content))
            return handler(request)

        client = AsyncOpenAI(api_key="fake", base_url=self.profile.base_url, max_retries=0,
                             http_client=httpx.AsyncClient(transport=httpx.MockTransport(send)))
        try:
            with patch.object(router, "resolve_profile", return_value=self.profile), \
                    patch.object(router, "_build_client", return_value=client):
                if narrator:
                    return [item async for item in router.stream_chat_events("narrator", [])]
                return await router.chat_completion("state_clerk", [], temperature=0.2)
        finally:
            self.assertTrue(client.is_closed())

    async def test_timeout_does_not_retry_without_parameters(self):
        def timeout(request):
            raise httpx.ReadTimeout("offline", request=request)
        for narrator in (True, False):
            self.requests.clear()
            with self.assertRaises(APITimeoutError):
                await self.run_model(timeout, narrator=narrator)
            self.assertEqual(len(self.requests), 1)

    async def test_unrelated_provider_error_is_not_replayed(self):
        for code in (400, 401, 429, 503):
            self.requests.clear()
            with self.assertRaises(APIStatusError):
                await self.run_model(lambda r: httpx.Response(code, json={"error": {"message": "invalid model"}}))
            self.assertEqual(len(self.requests), 1)

    async def test_unsupported_parameter_retries_once_and_preserves_others(self):
        def provider(request):
            if len(self.requests) == 1:
                return httpx.Response(400, json={"error": {"message": "Unsupported parameter: reasoning_effort"}})
            return httpx.Response(200, json={"id": "test", "object": "chat.completion", "created": 1,
                "model": "mock", "choices": [{"index": 0, "finish_reason": "stop",
                                               "message": {"role": "assistant", "content": "ok"}}]})
        self.profile.extra_params["stream_enabled"] = False
        for narrator in (True, False):
            self.requests.clear()
            result = await self.run_model(provider, narrator=narrator)
            self.assertEqual(result, [("content", "ok"), ("finish", "stop")] if narrator else "ok")
            first, second = self.requests
            self.assertEqual(first.pop("reasoning_effort"), "high")
            self.assertEqual(first, second)
            self.assertTrue(second["extra_setting"])

    async def test_normal_stream_is_accepted(self):
        def provider(request):
            chunk = {"id": "test", "object": "chat.completion.chunk", "created": 1, "model": "mock",
                     "choices": [{"index": 0, "delta": {"content": "ok"}, "finish_reason": "stop"}]}
            return httpx.Response(200, headers={"content-type": "text/event-stream"},
                                  content=f"data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n".encode())
        self.assertEqual(await self.run_model(provider, narrator=True), [("content", "ok"), ("finish", "stop")])

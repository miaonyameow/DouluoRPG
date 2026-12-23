import unittest, json
from unittest.mock import patch
import httpx
from app.services import llm_router as llm
from app.services.model_runtime import model_lifespan
from app.routers.config import fetch_available_models, test_generation as run_generation_test, test_role as run_role_test
from app.schemas.config import Connection, FetchModelsRequest
from test_stability import GameCase

PATH = "/api/config/api-profiles"


class Persistence(GameCase):
    def test_legacy_profile(self):
        row = {"role": "default", "api_key": "old", "model_name": "m"}
        item = self.c.put(PATH, json={"profiles": [row]}).json()["profiles"][0]
        self.assertEqual(item["connection"]["protocol"], "openai")
        self.assertEqual(llm.resolve_profile("world_director").api_key, "old")
        item["connection"] = {"protocol": "invalid"}
        self.assertEqual(self.c.put(PATH, json={"profiles": [item]}).status_code, 422)
        self.assertEqual(llm.resolve_profile("narrator").model_name, "m")


from app.services.providers import google_native as google


def stub_stream(*chunks):
    return httpx.Response(
        200,
        headers={"content-type": "text/event-stream"},
        content="".join("data: " + json.dumps(v) + "\n\n" for v in chunks),
    )


def google_result(text="ok", reason="STOP"):
    return {
        "candidates": [
            {
                "content": {"parts": [{"text": "hidden", "thought": True}, {"text": text}]},
                "finishReason": reason,
            }
        ],
        "usageMetadata": {"promptTokenCount": 8, "candidatesTokenCount": 2, "thoughtsTokenCount": 4},
    }


class Native(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.p = llm.ResolvedProfile(
            "default",
            "",
            "",
            "model-1",
            {},
            Connection(protocol="vertex", auth="adc", project="test-project"),
        )
        self.requests = []

    async def run_native(self, reply, stream=True, **kw):
        def send(req):
            self.requests.append(req)
            return reply

        with (
            patch("app.services.providers.native.httpx.AsyncClient", new=self.factory(send)),
            patch.object(llm, "resolve_profile", return_value=self.p),
        ):
            msgs = [{"role": "system", "content": "rules"}, {"role": "user", "content": "go"}]
            if stream:
                return [x async for x in llm.stream_chat_events("narrator", msgs)]
            return await llm.chat_completion("state_clerk", msgs, **kw)

    def factory(self, send):
        client = httpx.AsyncClient
        return lambda **kw: client(transport=httpx.MockTransport(send), **kw)

    async def test_vertex_catalog_adc_pages_without_generation(self):
        def send(req):
            self.requests.append(req)
            names = ["gemini-4-neon", "gemini-4-live", "gemini-embedding-001", "imagen-4"]
            page = {"nextPageToken": "next"}
            if req.url.params.get("pageToken") == "next":
                names = ["gemini-4-neon", "gemini-4-hydrogen", "gemini-3.5-flash-image"]
                page = {}
            page["publisherModels"] = [{"name": "publishers/google/models/" + n} for n in names]
            return httpx.Response(200, json=page)

        payload = FetchModelsRequest(connection=self.p.connection, role="default")
        with (
            patch("app.routers.config.db_session") as db,
            patch.object(google.GoogleClient, "refresh", return_value={}) as refresh,
            patch("httpx.AsyncClient", new=self.factory(send)),
        ):
            response = await fetch_available_models(payload)
        db.assert_not_called()
        url = "https://aiplatform.googleapis.com/v1beta1/publishers/google/models"
        refresh.assert_called_once_with(payload, "GET", url)
        self.assertIsNone(response.error)
        self.assertEqual(response.models, ["gemini-4-hydrogen", "gemini-4-neon"])
        self.assertEqual(len(self.requests), 2)
        for req in self.requests:
            self.assertEqual(req.method, "GET")
            self.assertEqual(str(req.url).split("?")[0], url)
            self.assertEqual(req.headers["x-goog-user-project"], "test-project")

    async def test_vertex_catalog_failures_and_relay_isolation(self):
        def send(req):
            self.requests.append(req)
            return httpx.Response(403, text="private diagnostics")

        c = Connection(protocol="vertex", auth="key", project="test-project", location="us")
        payload = FetchModelsRequest(connection=c, api_key="fake-key")
        with patch("httpx.AsyncClient", new=self.factory(send)):
            response = await fetch_available_models(payload)
            self.assertTrue(response.error)
            self.assertNotIn("private diagnostics", response.error)
            self.assertNotIn(payload.api_key, response.error)
            c.auth = "relay_key"
            payload.base_url = "https://relay.invalid/v1"
            self.assertTrue((await fetch_available_models(payload)).error)
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.requests[0].url.host, "us-aiplatform.googleapis.com")
        self.assertEqual(self.requests[0].headers["x-goog-api-key"], "fake-key")

    async def test_vertex_catalog_only_reuses_matching_saved_connection(self):
        c = Connection(protocol="vertex", auth="key", project="demo")
        payload = FetchModelsRequest(connection=c, role="narrator")
        with (
            patch("app.routers.config.db_session") as db,
            patch.object(google, "list_vertex_models", return_value=["gemini-4-neon"]) as catalog,
        ):
            conn = db.return_value.__enter__.return_value
            conn.execute.return_value.fetchone.return_value = {
                "base_url": "", "api_key": "fake-key", "connection_json": c.model_dump_json(),
            }
            response = await fetch_available_models(payload)
            self.assertEqual(response.models, ["gemini-4-neon"])
            self.assertEqual(catalog.await_args.args[0].api_key, "fake-key")
            self.assertEqual(payload.api_key, "")
            payload.use_saved_key = False
            self.assertTrue((await fetch_available_models(payload)).error)
            payload.use_saved_key = True
            payload.connection.project = "other-project"
            self.assertTrue((await fetch_available_models(payload)).error)
            catalog.assert_awaited_once()

    async def test_vertex_sdk_refresh_and_events(self):
        from unittest.mock import MagicMock

        credentials = MagicMock()

        def refresh(req, method, url, headers):
            headers["authorization"] = "Bearer token" + str(credentials.before_request.call_count)

        credentials.before_request.side_effect = refresh
        mock = patch("google.auth.default", return_value=(credentials, "google"))
        mock.start()
        self.addCleanup(mock.stop)
        async with model_lifespan() as runtime:
            for i in (1, 2):
                result = await self.run_native(stub_stream(google_result()))
                self.assertEqual(
                    result, [("reasoning", "hidden"), ("content", "ok"), ("finish", "stop")]
                )
                req = self.requests[-1]
                self.assertIn(
                    "/projects/test-project/locations/global/publishers/google/models/model-1:streamGenerateContent?alt=sse",
                    str(req.url),
                )
                self.assertEqual(req.headers["authorization"], "Bearer token" + str(i))
                self.assertEqual(
                    json.loads(req.content)["systemInstruction"]["parts"][0]["text"], "rules"
                )
            self.assertEqual(runtime.calls[0].output_tokens, 6)
            self.assertTrue(runtime.calls[0].reused)
            with self.assertRaises(RuntimeError):
                await self.run_native(
                    httpx.Response(200, json=google_result(reason="MAX_TOKENS")), False
                )

    async def test_service_account_target(self):
        self.p.connection.auth = "service_account"
        self.p.connection.location = "us-central1"
        self.assertIn("us-central1-aiplatform", google.endpoint(self.p, False))
        with self.assertRaises(ValueError):
            self.p.connection.validate_target("https://relay.invalid", "")
        with self.assertRaises(ValueError):
            google.service_account('{"type":"service_account","token_uri":"https://relay.invalid"}')
        with patch("google.oauth2.service_account.Credentials.from_service_account_info") as create:
            self.p.api_key = json.dumps(
                dict(type="service_account", token_uri="https://oauth2.googleapis.com/token")
            )
            self.assertEqual(
                await self.run_native(httpx.Response(200, json=google_result()), False), "ok"
            )
            create.return_value.before_request.assert_called_once()

    async def test_express_and_relays(self):
        self.p.api_key = "express-secret"
        for auth, base, expected in [
            ("express", "", "https://aiplatform.googleapis.com/v1/publishers/google/models/model-1"),
            (
                "key",
                "",
                "https://aiplatform.googleapis.com/v1/projects/test-project/locations/global/publishers/google/models/model-1",
            ),
            (
                "relay_key",
                "https://proxy.invalid/v1beta1",
                "https://proxy.invalid/v1beta1/projects/test-project/locations/global/publishers/google/models/model-1",
            ),
            (
                "relay_bearer",
                "https://proxy.invalid/g/{location}/{model}",
                "https://proxy.invalid/g/global/model-1",
            ),
        ]:
            self.p.connection.auth = auth
            self.p.base_url = base
            await self.run_native(stub_stream(google_result()))
            req = self.requests[-1]
            self.assertEqual(str(req.url), expected + ":streamGenerateContent?alt=sse")
            self.assertEqual(
                req.headers["authorization" if auth == "relay_bearer" else "x-goog-api-key"],
                ("Bearer " if auth == "relay_bearer" else "") + self.p.api_key,
            )


class CredentialIsolation(GameCase):
    def test_endpoint_change(self):
        p = {
            "role": "default",
            "connection": {"protocol": "vertex", "auth": "express"},
            "api_key": "my-private",
            "model_name": "m",
        }
        res = self.c.put(PATH, json={"profiles": [p]})
        self.assertNotIn("my-private", res.text)
        p = res.json()["profiles"][0]
        p.update(base_url="https://proxy.invalid")
        p["connection"]["auth"] = "relay_key"
        self.assertEqual(self.c.put(PATH, json={"profiles": [p]}).status_code, 400)
        for url in ["http://example.org", "https://example.org/?key=1", "https://name@host"]:
            p.update(api_key="new-key", base_url=url)
            self.assertEqual(self.c.put(PATH, json={"profiles": [p]}).status_code, 400)
        self.assertEqual(llm.resolve_profile("default").api_key, "my-private")


class Studio(unittest.IsolatedAsyncioTestCase):
    async def test_studio_models_and_pagination(self):
        def send(req):
            self.assertEqual(req.headers["x-goog-api-key"], "secret")
            self.assertEqual(req.url.path, "/v1beta/models")
            if "pageToken" in req.url.params:
                return httpx.Response(
                    200,
                    json={
                        "models": [
                            {
                                "name": "models/gemini-x",
                                "supportedGenerationMethods": ["generateContent"],
                            }
                        ]
                    },
                )
            return httpx.Response(
                200,
                json={
                    "models": [{"name": "embed", "supportedGenerationMethods": ["embedContent"]}],
                    "nextPageToken": "next",
                },
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(send)) as client:
            self.assertEqual(await google.list_models(client, "", "secret"), ["gemini-x"])

    async def test_studio_turns_and_blocks(self):
        p = llm.ResolvedProfile(
            "default", "", "secret", "models/gemini-x", {}, Connection(protocol="gemini")
        )

        def send(req):
            self.assertEqual(req.url.host, "generativelanguage.googleapis.com")
            self.assertEqual(req.url.path, "/v1beta/models/gemini-x:streamGenerateContent")
            self.assertEqual(
                [i["role"] for i in json.loads(req.content)["contents"]], ["user", "model", "user"]
            )
            return stub_stream({"promptFeedback": {"blockReason": "SAFETY"}})

        with (
            patch("app.services.providers.native.httpx.AsyncClient", new=Native.factory(self, send)),
            patch.object(llm, "resolve_profile", return_value=p),
        ):
            events = [
                x
                async for x in llm.stream_chat_events(
                    "narrator",
                    [{"role": role, "content": "x"} for role in ["user", "assistant", "user"]],
                )
            ]
        self.assertEqual(events, [("finish", "content_filter")])


class Claude(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.p = llm.ResolvedProfile(
            "default", "", "test", "claude", {}, Connection(protocol="anthropic")
        )
        self.requests = []

    factory = Native.factory
    run_native = Native.run_native

    async def test_messages_eof_and_usage(self):
        chunks = [
            {
                "type": "message_start",
                "message": {"usage": {"input_tokens": 3, "cache_read_input_tokens": 4}},
            },
            {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "plan"}},
            {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "story"}},
            {
                "type": "message_delta",
                "delta": {"stop_reason": "end_turn"},
                "usage": {"output_tokens": 6},
            },
        ]
        result = await self.run_native(stub_stream(*chunks))
        self.assertEqual(result, [("reasoning", "plan"), ("content", "story")])
        async with model_lifespan() as runtime:
            self.assertEqual(
                (await self.run_native(stub_stream(*chunks, {"type": "message_stop"})))[-1],
                ("finish", "stop"),
            )
            self.assertEqual((runtime.calls[0].input_tokens, runtime.calls[0].output_tokens), (7, 6))
        req = self.requests[0]
        self.assertEqual(req.url.path, "/v1/messages")
        self.assertEqual(req.headers["x-api-key"], "test")
        self.assertEqual(json.loads(req.content)["system"], "rules")

    async def test_non_stream(self):
        result = await self.run_native(
            httpx.Response(
                200, json={"content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn"}
            ),
            False,
        )
        self.assertEqual(result, "ok")
        with self.assertRaises(RuntimeError):
            await self.run_native(
                httpx.Response(200, json={"content": [], "stop_reason": "refusal"}), False
            )


class Structured(unittest.TestCase):
    def test_gemini4_effort_and_budget_do_not_rewrite_profiles(self):
        for protocol in ("vertex", "gemini"):
            for model in ("neon", "hydrogen", "argon", "carbon"):
                with self.subTest(protocol=protocol, model=model):
                    params = dict(thinking_enabled=True, thinking_budget=4096, top_p=0.7)
                    original = params.copy()
                    p = llm.ResolvedProfile(
                        "default", "", "", "models/gemini-4-" + model, params,
                        Connection(protocol=protocol),
                    )
                    cfg = google.payload(p, [], {}, None)["generationConfig"]
                    self.assertEqual(cfg, {"topP": 0.7})
                    params["reasoning_effort"] = "minimal"
                    cfg = google.payload(p, [], {}, None)["generationConfig"]
                    self.assertEqual(cfg["thinkingConfig"], {"thinkingLevel": "LOW"})
                    maximum = "XHIGH" if model in ("neon", "hydrogen") else "HIGH"
                    for effort, level in [("low", "LOW"), ("medium", "MEDIUM"), ("high", "HIGH"), ("xhigh", maximum)]:
                        overrides = dict(reasoning_effort=effort, thought_summary=True)
                        cfg = google.payload(p, [], overrides, None)["generationConfig"]
                        self.assertEqual(cfg["thinkingConfig"], {"thinkingLevel": level, "includeThoughts": True})
                    self.assertEqual(params, {**original, "reasoning_effort": "minimal"})

    def test_legacy_google_thinking_stays_unchanged(self):
        params = dict(thinking_enabled=True, thinking_budget=2048)
        self.assertEqual(google.thinking_config("gemini-2.5-pro", params), {"thinkingBudget": 2048})
        params["reasoning_effort"] = "minimal"
        self.assertEqual(google.thinking_config("gemini-3.5-flash", params), {"thinkingLevel": "MINIMAL"})

    def test_dynamic_settlement_and_closed_director(self):
        p = llm.ResolvedProfile(
            "default",
            "",
            "k",
            "gemini",
            dict(thinking_enabled=True, thinking_budget=3000),
            Connection(protocol="gemini"),
        )
        p.output = "settlement"
        config = google.payload(p, [], {}, None)["generationConfig"]
        self.assertEqual(config["thinkingConfig"]["thinkingBudget"], 3000)
        self.assertEqual(config["responseMimeType"], "application/json")
        self.assertNotIn("responseJsonSchema", config)
        p.output = "director"
        config = google.payload(p, [], {"reasoning_effort": "low"}, None)["generationConfig"]
        self.assertIn("arc_beats", config["responseJsonSchema"]["required"])
        self.assertEqual(config["thinkingConfig"], {"thinkingLevel": "LOW"})
        p.output = None
        self.assertNotIn("responseMimeType", google.payload(p, [], {}, None)["generationConfig"])

    def test_claude_budget_and_format(self):
        from app.services.providers.anthropic import payload

        p = llm.ResolvedProfile(
            "default",
            "",
            "k",
            "claude",
            dict(structured_output="schema", thinking_budget=4096, thinking_enabled=True),
            Connection(protocol="anthropic"),
            "danmaku",
        )
        body = payload(p, [], False, {}, 0.4)
        self.assertGreater(body["max_tokens"], 4096)
        self.assertNotIn("temperature", body)
        self.assertEqual(body["output_config"]["format"]["type"], "json_schema")
        body = payload(p, [], False, {"reasoning_effort": "medium"}, 0)
        self.assertEqual(body["thinking"]["type"], "adaptive")


class Plans(GameCase):
    def test_plans_private_atomic_and_reversible(self):
        endpoint = "/api/config/model-presets"
        original = {
            "role": "default",
            "connection": {"protocol": "gemini"},
            "model_name": "first",
            "api_key": "never-return",
        }
        r = self.c.put(PATH, json={"profiles": [original], "save_as": "常用"})
        self.assertEqual(r.status_code, 200)
        listed = self.c.get(endpoint)
        self.assertNotIn("never-return", listed.text + r.text)
        self.assertEqual(set(listed.json()[0]), {"id", "name"})
        edited = {**original, "model_name": "second", "api_key": "replacement"}
        self.assertEqual(
            self.c.put(PATH, json={"profiles": [edited], "save_as": "常用"}).status_code, 409
        )
        self.assertEqual(llm.resolve_profile("default").model_name, "first")
        self.c.put(PATH, json={"profiles": [edited]}).raise_for_status()
        url = endpoint + "/" + str(listed.json()[0]["id"])
        self.assertNotIn("never-return", self.c.post(url + "/apply").text)
        self.assertEqual(llm.resolve_profile("default").api_key, "never-return")
        self.c.delete(url).raise_for_status()
        self.assertEqual(self.c.post(url + "/apply").status_code, 404)
        self.assertEqual(self.c.get(endpoint).json(), [])

    def test_schema_errors_do_not_echo_secrets(self):
        r = self.c.put(PATH, json={"profiles": [{"api_key": "sensitive-value"}]})
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("sensitive-value", r.text)


class Failover(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.first = llm.ResolvedProfile(
            "narrator", "", "k", "a", {}, Connection(protocol="gemini", fallback_role="default")
        )
        self.second = llm.ResolvedProfile(
            "default", "", "other", "b", {}, Connection(protocol="anthropic", fallback_role="narrator")
        )
        self.sent = []

    async def chat(self, reply):
        def send(req):
            self.sent.append(req)
            if req.url.host.startswith("generative"):
                return reply
            return stub_stream(
                {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "backup"}},
                {"type": "message_delta", "delta": {"stop_reason": "end_turn"}},
                {"type": "message_stop"},
            )

        with (
            patch.object(
                llm,
                "resolve_profile",
                side_effect=lambda role: self.first if role == "narrator" else self.second,
            ),
            patch("app.services.providers.native.httpx.AsyncClient", new=Native.factory(self, send)),
        ):
            return [x async for x in llm.stream_chat_events("narrator", [])]

    async def test_quota_cooldown_and_isolation(self):
        async with model_lifespan() as runtime:
            for _ in range(2):
                result = await self.chat(httpx.Response(429, headers={"Retry-After": "15"}))
                self.assertIn(("content", "backup"), result)
            self.assertEqual(len(self.sent), 3)
            self.assertEqual(runtime.calls[0].failover_from, "narrator")
            self.assertEqual(self.sent[-1].headers["x-api-key"], "other")
            self.assertNotIn("x-goog-api-key", self.sent[-1].headers)
            self.assertEqual(runtime.calls[-1].http_status, 429)
            await runtime.invalidate()
            self.assertFalse(runtime.cooldowns)

    async def test_no_replay(self):
        for reply in (
            httpx.Response(401),
            httpx.Response(403),
            httpx.Response(400),
            stub_stream(google_result(reason=None), {"error": {"code": 503}}),
        ):
            self.sent = []
            with self.assertRaises(RuntimeError):
                await self.chat(reply)
            self.assertEqual(len(self.sent), 1)
        self.first.connection.fallback_role = None
        with self.assertRaises(RuntimeError):
            await self.chat(httpx.Response(503))
        self.assertEqual(len(self.sent), 2)


class Billing(unittest.TestCase):
    def test_pricing_keeps_missing_and_zero_distinct(self):
        from app.services.model_runtime import Call
        from app.schemas.config import Pricing

        c = Call("default", "m", False)
        rates = Pricing(currency="CNY", input=4, output=10, cached=0, write=8)
        c.estimate(rates)
        self.assertIsNone(c.estimated_cost)
        c.input_tokens = 1000
        c.cached_tokens = 200
        c.cache_write_tokens = 100
        c.output_tokens = 50
        c.estimate(rates)
        self.assertAlmostEqual(c.estimated_cost, (700 * 4 + 100 * 8 + 50 * 10) / 1e6)
        self.assertEqual(c.currency, "CNY")
        with self.assertRaises(ValueError):
            Pricing(input=-1)

    def test_thought_tokens_not_billed_twice(self):
        from app.services.model_runtime import Call
        from app.schemas.config import Pricing

        c = Call("narrator", "m", True, input_tokens=100, output_tokens=50, thought_tokens=30)
        c.estimate(Pricing(input=1, output=2))
        self.assertEqual(c.estimated_cost, 0.0002)


class ReleaseProtocols(unittest.IsolatedAsyncioTestCase):
    async def test_probe_uses_version_from_this_response_only(self):
        p = llm.ResolvedProfile("default", "", "offline", "gemini-4-argon", {}, Connection(protocol="gemini"))
        responses = iter([
            stub_stream({"modelVersion": "gemini-4-carbon"}, google_result(), {"modelVersion": ""}),
            stub_stream(google_result()),
            httpx.Response(200, json=[google_result(), {"modelVersion": "gemini-4-carbon-001"}]),
        ])
        with (
            patch.object(llm, "resolve_profile", return_value=p),
            patch("httpx.AsyncClient", new=Native.factory(self, lambda req: next(responses))),
        ):
            async with model_lifespan():
                expected = {"protocol": "gemini", "model": "gemini-4-argon"}
                self.assertEqual(await run_role_test("default"), {**expected, "modelVersion": "gemini-4-carbon"})
                self.assertEqual(await run_role_test("default"), expected)
                self.assertEqual((await run_role_test("default"))["modelVersion"], "gemini-4-carbon-001")

    async def test_joint_probe_tracks_versions_across_failover_and_inheritance(self):
        primary = llm.ResolvedProfile(
            "narrator", "", "offline", "gemini-4-neon", {},
            Connection(protocol="gemini", fallback_role="default"),
        )
        fallback = llm.ResolvedProfile(
            "default", "", "offline", "gemini-4-argon", {},
            Connection(protocol="vertex", auth="key", project="demo"),
        )
        requests = []

        def send(req):
            requests.append(req)
            if len(requests) == 1:
                return httpx.Response(503)
            if len(requests) == 2:
                return stub_stream(google_result(), {"modelVersion": "gemini-4-argon-001"})
            return httpx.Response(200, json={**google_result(), "modelVersion": "gemini-4-argon-002"})

        with (
            patch.object(llm, "resolve_profile", side_effect=lambda role: primary if role == "narrator" else fallback),
            patch("httpx.AsyncClient", new=Native.factory(self, send)),
        ):
            result = await run_generation_test()
        self.assertTrue(result["ok"])
        self.assertEqual(len(requests), 3)
        self.assertIn(":streamGenerateContent", requests[1].url.path)
        self.assertIn(":generateContent", requests[2].url.path)
        self.assertEqual(json.loads(requests[2].content)["generationConfig"]["responseMimeType"], "application/json")
        for role, suffix in [("narrator", "001"), ("state_clerk", "002")]:
            self.assertEqual(result[role], {
                "protocol": "vertex", "model": "gemini-4-argon", "modelVersion": "gemini-4-argon-" + suffix,
            })

    def test_retry_date_and_limits(self):
        from app.services.providers.native import ProviderError

        self.assertEqual(llm._pause(ProviderError(429, "10")), 10)
        self.assertEqual(llm._pause(ProviderError(429, "Thu, 01 Jan 1970 00:00:00 GMT")), 1)
        self.assertEqual(llm._pause(ProviderError(429, "bad")), 30)

    async def test_google_auth_expiry_and_parallel_waiters(self):
        import asyncio
        from google.oauth2.credentials import Credentials
        from datetime import datetime, timedelta, timezone

        cred = Credentials(token=None)
        refreshed = []

        def refresh(req):
            refreshed.append(True)
            cred.token = "offline-" + str(len(refreshed))
            cred.expiry = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1)

        cred.refresh = refresh
        p = llm.ResolvedProfile(
            "default", "", "", "m", {}, Connection(protocol="vertex", auth="adc", project="offline")
        )
        client = google.GoogleClient(True)
        client.creds = cred
        try:
            batch = await asyncio.gather(*(client.headers(p) for _ in range(12)))
            self.assertTrue(all(h["authorization"] == "Bearer offline-1" for h in batch))
            cred.expiry = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)
            self.assertEqual((await client.headers(p))["authorization"], "Bearer offline-2")
            self.assertEqual(len(refreshed), 2)
        finally:
            await client.close()

    async def test_interrupted_stream_closes_transport(self):
        from app.services.providers.native import NativeClient
        from unittest.mock import AsyncMock

        p = llm.ResolvedProfile("default", "", "k", "m", {}, Connection(protocol="gemini"))
        with patch(
            "app.services.providers.native.httpx.AsyncClient",
            new=Native.factory(self, lambda req: stub_stream(google_result())),
        ):
            client = google.GoogleClient(True)
        with (
            patch.object(llm, "resolve_profile", return_value=p),
            patch.object(llm, "_build_client", return_value=client),
        ):
            stream = llm.stream_chat_events("narrator", [])
            self.assertEqual((await anext(stream))[0], "reasoning")
            await stream.aclose()
            self.assertTrue(client.http.is_closed)

    async def test_json_stream_relay_and_probe(self):
        p = llm.ResolvedProfile("default", "", "k", "m", {}, Connection(protocol="gemini"))
        with (
            patch(
                "app.services.providers.native.httpx.AsyncClient",
                new=Native.factory(self, lambda req: httpx.Response(200, json=[google_result()])),
            ),
            patch.object(llm, "resolve_profile", return_value=p),
        ):
            self.assertEqual(await llm.probe("default"), {"protocol": "gemini", "model": "m"})
            with self.assertRaises(llm.LLMConfigError):
                await llm.probe("narrator")


class KeepAlive(unittest.IsolatedAsyncioTestCase):
    async def test_drain_message_stop_before_returning_client(self):
        done = []

        class Body(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'data: {"type":"message_delta","delta":{"stop_reason":"end_turn"}}\n\n'
                yield b'data: {"type":"message_stop"}\n\n'
                yield b": heartbeat\n\n"
                done.append(True)

        p = llm.ResolvedProfile("default", "", "test", "claude", {}, Connection(protocol="anthropic"))

        def reply(req):
            return httpx.Response(200, headers={"content-type": "text/event-stream"}, stream=Body())

        with (
            patch("app.services.providers.native.httpx.AsyncClient", new=Native.factory(self, reply)),
            patch.object(llm, "resolve_profile", return_value=p),
        ):
            result = [x async for x in llm.stream_chat_events("narrator", [])]
        self.assertEqual(result, [("finish", "stop")])
        self.assertEqual(done, [True])

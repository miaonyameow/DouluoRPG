"""Offline HTTP exercise of the actual model SDK, streaming parser and connection pool."""
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import db
from app.main import app


class ModelStub(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_POST(self):
        if self.path != "/v1/chat/completions" or self.headers.get("Authorization") != "Bearer offline":
            self.send_error(400)
            return
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        streaming = bool(req.get("stream"))
        self.server.calls.append((streaming, self.client_address[1]))
        common = dict(id="test", model="local", created=10)
        usage = dict(prompt_tokens=120, completion_tokens=12, total_tokens=132)
        if streaming:
            common["object"] = "chat.completion.chunk"
            chunks = [
                dict(choices=[dict(index=0, delta=dict(role="assistant", content="登上山顶。"), finish_reason=None)]),
                dict(choices=[dict(index=0, delta={}, finish_reason="stop")]),
                dict(choices=[], usage=usage),
            ]
            text = "".join("data: " + json.dumps({**common, **c}) + "\n\n" for c in chunks) + "data: [DONE]\n\n"
        else:
            content = json.dumps(dict(stm_summary="抵达山顶", gold_delta=7))
            choice = dict(index=0, message=dict(role="assistant", content=content), finish_reason="stop")
            text = json.dumps(dict(**common, object="chat.completion", choices=[choice], usage=usage))
        body = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream" if streaming else "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ModelIntegration(unittest.TestCase):
    def test_stream_settle_and_reuse(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(db, "DB_PATH", Path(tmp) / "game.db"), \
                ThreadingHTTPServer(("127.0.0.1", 0), ModelStub) as server, TestClient(app) as c:
            server.calls = []
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/v1"
                item = dict(role="default", base_url=url, api_key="offline", model_name="local")
                c.put("/api/config/api-profiles", json={"profiles": [item]}).raise_for_status()
                sid = c.post("/api/saves", json={"name": "test", "enable_danmaku": False}).json()["id"]
                for n in (1, 2):
                    stream = c.post(f"/api/saves/{sid}/turn/stream", json={"content": "登山"})
                    event = json.loads(stream.text.strip().splitlines()[-1][5:])
                    self.assertEqual(event["type"], "done", event)
                    self.assertEqual(event["content"], "登上山顶。")
                    result = c.post(f"/api/saves/{sid}/turn/settle", json={"message_id": event["assistant_message_id"]})
                    self.assertEqual(result.json()["state_status"], "done", result.text)
                    self.assertEqual(result.json()["character"]["gold_coins"], n * 7)
                stats = c.get("/api/config/model-usage").json()
                self.assertEqual(stats["clients"], 2)
                self.assertEqual(len(stats["calls"]), 4)
                self.assertTrue(all(call["input_tokens"] == 120 for call in stats["calls"]))
                self.assertEqual(sum(call["reused"] for call in stats["calls"]), 2)
                self.assertEqual(server.calls[:2], server.calls[2:])
                self.assertNotIn("offline", str(stats))
                c.post("/api/config/test-generation").raise_for_status()
                self.assertEqual(len(server.calls), 6)
            finally:
                server.shutdown()
                worker.join(timeout=3)

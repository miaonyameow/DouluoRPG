"""Offline failure drill for the packaged ASGI app. Run with backend Python and -B."""

import json, os, sys, threading, zipfile, tempfile, hashlib
from collections import Counter
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
VERSION = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf8"))["version"]
ZIP = ROOT / "release" / f"DouluoRPG-v{VERSION}-core-win.zip"
counts = Counter()
mode = "auth"


class Faults(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        code = 200
        mime = "text/event-stream"
        if self.path == "/v1/messages":
            assert self.headers.get("x-api-key") == "alt-key" and not self.headers.get("Authorization")
            counts["backup"] += 1
            frames = [
                {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "渡船靠岸。"}},
                {"type": "message_delta", "delta": {"stop_reason": "end_turn"}},
                {"type": "message_stop"},
            ]
        elif self.path == "/v1/chat/completions":
            assert self.headers.get("Authorization") == "Bearer clerk-key"
            counts["clerk"] += 1
            mime = "application/json"
            frames = {
                "id": "x",
                "model": "clerk",
                "created": 1,
                "object": "chat.completion",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": json.dumps({"gold_delta": 7, "stm_summary": "靠岸"}),
                        },
                    }
                ],
            }
        else:
            assert self.headers.get("Authorization") == "Bearer primary-key"
            counts[mode] += 1
            code = {"auth": 401, "quota": 429, "unavailable": 503}.get(mode, 200)
            if code != 200:
                mime = "application/json"
                frames = {"error": {"code": code, "message": "private-server-details"}}
            else:
                frames = [{"candidates": [{"content": {"parts": [{"text": "未写完的正文"}]}}]}]
                if mode == "refusal":
                    frames[0]["candidates"][0]["finishReason"] = "SAFETY"
                if mode == "limit":
                    frames[0]["candidates"][0]["finishReason"] = "MAX_TOKENS"
                if mode == "late":
                    frames.append({"error": {"code": 503}})
        body = (
            json.dumps(frames)
            if mime == "application/json"
            else "".join("data: " + json.dumps(f) + "\n\n" for f in frames)
        ).encode()
        if mode in ("auth","late","quota","unavailable"):
            self.close_connection=True
        self.send_response(code)
        if code == 429:
            self.send_header("Retry-After", "60")
        if self.close_connection:self.send_header("Connection","close")
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(root, port):
    global mode
    sys.path.insert(0, str(root / "backend"))
    os.environ["DOULUO_MODS_DIR"] = str(root / "mods")
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    from app.main import app
    from app import db

    assert db.DB_PATH.resolve().is_relative_to(root.resolve())
    url = f"http://127.0.0.1:{port}/v1"
    rows = [
        dict(
            role=role,
            base_url=url,
            enabled=True,
            model_name=name,
            api_key=name + "-key",
            connection=conn,
        )
        for role, name, conn in [
            (
                "narrator",
                "primary",
                dict(protocol="vertex", auth="relay_bearer", fallback_role="default"),
            ),
            ("default", "alt", dict(protocol="anthropic")),
            ("state_clerk", "clerk", dict(protocol="openai")),
        ]
    ]
    with TestClient(app) as c:

        def config():
            c.put("/api/config/api-profiles", json={"profiles": rows}).raise_for_status()

        config()
        sid = c.post("/api/saves", json=dict(name="离线", enable_danmaku=False)).json()["id"]
        path = f"/api/saves/{sid}"

        def turn():
            r = c.post(path + "/turn/stream", json={"content": "静静观察"})
            r.raise_for_status()
            assert "primary-key" not in r.text and "private-server-details" not in r.text
            return json.loads(r.text.strip().splitlines()[-1][5:])

        def archive():
            r = c.get(f"/api/campaigns/{sid}/export")
            r.raise_for_status()
            return r.content

        original = archive()
        for mode in ("auth", "eof", "refusal", "limit", "late"):
            for n in range(20):
                event = turn()
                assert event["type"] == "error", (mode, event["type"])
                assert archive() == original, mode
            assert counts[mode] == 20 and counts["backup"] == 0, counts
            print(mode, "20 failed turns, original byte-identical; no alternate")
        for mode in ("unavailable", "quota", "quota"):
            event = turn()
            assert event["type"] == "done" and event["content"] == "渡船靠岸。", event.get("type")
            c.post(
                path + "/turn/settle", json={"message_id": event["assistant_message_id"]}
            ).raise_for_status()
        assert counts["quota"] == 1 and counts["backup"] == 3 and counts["clerk"] == 3, counts
        assert len(c.get(path + "/messages").json()) == 6
        stats = c.get("/api/config/model-usage")
        assert all(
            x not in stats.text
            for x in ("primary-key", "clerk-key", "alt-key", "private-server-details", "未写完的正文")
        )
        assert sum(1 for x in stats.json()["calls"] if x["failover_from"]) == 3
        config()
        assert c.get("/api/config/model-usage").json()["clients"] == 0
    with TestClient(app) as c:
        state = c.get(path + "/state").json()
        assert state["character"]["gold_coins"] == 21 and state["save"]["current_turn"] == 3
        with db.db_session() as conn:
            assert conn.execute("pragma integrity_check").fetchone()[0] == "ok"
            assert not conn.execute("pragma foreign_key_check").fetchall()
    print("PASS", dict(counts), "reopen + SQLite OK")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    print(ZIP.name, hashlib.sha256(ZIP.read_bytes()).hexdigest())
    with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", 0), Faults) as server:
        with zipfile.ZipFile(ZIP) as z:
            z.extractall(tmp)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            run(next(Path(tmp).glob("*/backend")).parent, server.server_port)
        finally:
            server.shutdown()
            worker.join(timeout=3)

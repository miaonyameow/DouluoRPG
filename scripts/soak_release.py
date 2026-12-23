"""Offline release QA. Run using backend/.venv Python with -B.
Uses a fresh directory, TestClient, and an independent loopback HTTP endpoint.
No player database, profile, or external model service is used.
"""
import datetime as dt
import ctypes
import hashlib
import json
import os
import statistics
import sys
import tempfile
import threading
import time
import zipfile
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
VERSION = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))["version"]
ZIP = ROOT / "release" / f"DouluoRPG-v{VERSION}-core-win.zip"
MIXED = "--mixed" in sys.argv
PROTOCOLS = ("openai", "vertex", "anthropic", "gemini")
protocol_calls = Counter()
MODS = []
TOTAL = 1000
calls = Counter()
ports = set()
bodies = []
written = 0


def log(*args):
    print(*args, flush=True)


def resource_sample():
    if sys.platform != "win32":
        return {}
    from ctypes import wintypes as wt

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wt.DWORD), ("faults", wt.DWORD)] + [
            (f, ctypes.c_size_t) for f in (
                "peak_rss", "rss", "peak_paged", "paged", "peak_nonpaged",
                "nonpaged", "pagefile", "peak_pagefile", "private",
            )
        ]
    stats = Counters()
    stats.cb = ctypes.sizeof(stats)
    proc = wt.HANDLE(-1)
    handles = wt.DWORD()
    assert ctypes.windll.psapi.GetProcessMemoryInfo(proc, ctypes.byref(stats), stats.cb)
    assert ctypes.windll.kernel32.GetProcessHandleCount(proc, ctypes.byref(handles))
    return {**{k + "_MiB": round(getattr(stats, k)/2**20, 1)
               for k in ("private", "rss", "peak_rss")}, "handles": handles.value}


def prose(n):
    places = ("城墙", "渡口", "石桥", "学院", "药坊", "河岸", "山道", "旧书铺")
    return "\n\n".join(
        f"第{n}次行程，沿着{places[(n+i)%8]}前进。远处第{n*20+i}声钟响时，队伍在路旁停下。"
        "你把今天路上的所见所闻记在手册里，又翻过旧页核对昨日记录的路线。"
        f"同伴在地图上标出第{i+1}处记号，收好干粮和草药，继续赶路。"
        for i in range(12)
    )


def switch_routes(c,port,rotation):
    profiles=[]
    for index, role in enumerate(("narrator","state_clerk","world_director","default")):
        kind=PROTOCOLS[(rotation+index)%4]
        connection=dict(protocol=kind,pricing=dict(input=1,output=2))
        if kind=="vertex":connection.update(auth="relay_bearer",project="offline")
        profiles.append(dict(role=role,model_name=role,enabled=True,api_key="offline-"+kind,
                             base_url=f"http://127.0.0.1:{port}",connection=connection))
        if kind=="openai":profiles[-1]["base_url"]+="/v1"
    result=c.put("/api/config/api-profiles",json={"profiles":profiles})
    assert result.is_success,result.text[:120]
    log("Routing",[(p["model_name"],p["connection"]["protocol"]) for p in profiles])


def decode(path,headers,data):
    if path=="/v1/chat/completions":
        assert headers.get("Authorization")==("Bearer offline-openai" if MIXED else "Bearer offline")
        return "openai",data["model"],data["messages"][0]["content"],data.get("stream")
    assert MIXED
    if path=="/v1/messages":
        assert headers.get("anthropic-version")=="2023-06-01" and headers.get("x-api-key")=="offline-anthropic"
        return "anthropic",data["model"],data.get("system",""),data["stream"]
    if path.startswith("/v1beta/models/"):
        kind="gemini"
        assert headers.get("x-goog-api-key")=="offline-gemini"
    else:
        kind="vertex"
        assert path.startswith("/v1/projects/offline/locations/global/publishers/google/models/")
        assert headers.get("Authorization")=="Bearer offline-vertex"
    assert data["contents"]
    role=path.split("/")[-1].split(":")[0]
    if role=="state_clerk":assert data["generationConfig"]["responseMimeType"]=="application/json"
    system="\n".join(p["text"] for p in data.get("systemInstruction",{}).get("parts",[]))
    return kind,role,system,path.endswith(":streamGenerateContent?alt=sse")


def native_reply(kind,stream,parts):
    if kind=="anthropic":
        usage=dict(input_tokens=120,output_tokens=12,cache_read_input_tokens=0)
        if not stream:
            return json.dumps(dict(type="message",stop_reason="end_turn",usage=usage,content=[dict(type="text",text=parts[0])]))
        chunks=[dict(type="message_start",message=dict(usage=usage))]
        chunks.extend(dict(type="content_block_delta",delta=dict(type="text_delta",text=s)) for s in parts)
        chunks.extend([dict(type="message_delta",delta=dict(stop_reason="end_turn"),usage=usage),dict(type="message_stop")])
    else:
        chunks=[dict(candidates=[dict(content=dict(parts=[dict(text=s)]))]) for s in parts]
        chunks[-1]["candidates"][0]["finishReason"]="STOP"
        chunks[-1]["usageMetadata"]=dict(promptTokenCount=120,candidatesTokenCount=12)
        if not stream:return json.dumps(chunks[0])
    return "".join("data: "+json.dumps(c,ensure_ascii=False)+"\n\n" for c in chunks)


class Endpoint(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def log_message(self, *args):
        pass

    def do_POST(self):
        global written
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        ports.add(self.client_address[1])
        kind,role,system,stream=decode(self.path,self.headers,data)
        protocol_calls[(kind,role)]+=1
        common = dict(id="offline", model=role, created=10)
        usage = dict(prompt_tokens=120, completion_tokens=12, total_tokens=132)
        if stream:
            calls["narrator"] += 1
            written += 1
            body = prose(written)
            bodies.append(len(body))
            common["object"] = "chat.completion.chunk"
            pieces = ["<turn_check>本地检查</turn_check>"] + [
                body[i:i+128] for i in range(0, len(body), 128)
            ]
            chunks = [dict(choices=[dict(index=0, delta=dict(content=piece), finish_reason=None)])
                      for piece in pieces]
            chunks += [dict(choices=[dict(index=0, delta={}, finish_reason="stop")]),
                       dict(choices=[], usage=usage)]
            text = "".join("data: " + json.dumps({**common, **c}, ensure_ascii=False) + "\n\n"
                           for c in chunks) + "data: [DONE]\n\n"
            content_type = "text/event-stream"
        else:
            if role == "state_clerk":
                calls["clerk"] += 1
                content = json.dumps(dict(stm_summary=f"行程{written}，在沿途比对手册地图并与同伴交流，"
                                          "检查草药和干粮，记下未走过的岔路。",
                                          gold_delta=7), ensure_ascii=False)
            elif "长期记忆归约引擎" in system:
                calls["compact"] += 1
                content = f"行程{written-6}至{written}，队伍一路收集情报，检查补给，逐段记录地图。"
            elif "watched_npc_updates" in system:
                calls["pulse"] += 1
                rumor = dict(title=f"渡口消息{written}", content="渡口重新开放，船家们升起了帆。",
                             location="史莱克城", source="商旅", category="rumor")
                content = json.dumps(dict(summary="渡口复航", rumors=[rumor]), ensure_ascii=False)
            else:
                calls["other_director"] += 1
                content = json.dumps(dict(skip_log=True, deviation_delta=0, summary="按原计划继续"))
            text = json.dumps(dict(**common, object="chat.completion", usage=usage, choices=[
                dict(index=0, message=dict(role="assistant", content=content), finish_reason="stop")
            ]), ensure_ascii=False)
            content_type = "application/json"
        if kind!="openai":text=native_reply(kind,stream,pieces if stream else [content])
        out = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def req(c, url, **body):
    r = c.post(url, json=body) if body else c.get(url)
    assert r.is_success, (url, r.status_code, r.text[:180])
    return r.json()


def play(c, sid, n):
    base = f"/api/saves/{sid}/"
    stream = c.post(base+"turn/stream", json={"content": f"沿途观察，将行程第{n}段写进地图。"})
    assert stream.is_success, (n, stream.status_code)
    last = json.loads(stream.text.strip().splitlines()[-1][5:])
    assert last["type"] == "done", (n, last.get("type"), str(last)[:180])
    assert last["content"] == prose(written), (n, len(last["content"]), len(prose(written)))
    mid = last["assistant_message_id"]
    result = req(c, base+"turn/settle", message_id=mid)
    assert result["state_status"] == "done", (n, result.get("error"))
    assert result["character"]["gold_coins"] == n*7, n
    assert result["save"]["current_turn"] == n, n
    assert any(f"金魂币 {(n-1)*7} → {n*7}" in line for line in result["journal"]), n
    if n == 1:
        c.put(base+f"reading/{mid}/favorite",json={"text":prose(1)[:20]}).raise_for_status()
    assert not result["character"]["mod_states"]
    for msg in result.get("warnings", []):
        assert "备份未完成" not in msg and "后续任务未完成" not in msg, (n, msg)
    if n % 100 == 0:
        again = req(c, base+"turn/settle", message_id=mid)
        assert again["character"]["gold_coins"] == n*7


def run(root, port):
    sys.path.insert(0, str(root/"backend"))
    os.environ["DOULUO_MODS_DIR"]=str(root/"mods")
    os.environ["DOULUO_WEB_DIR"] = str(root/"web")
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    from app.main import app
    from app import db
    assert db.DB_PATH.resolve().is_relative_to(root.resolve()) and not db.DB_PATH.exists()
    with TestClient(app) as c:
        assert req(c, "/api/health")["version"] == VERSION
        profiles = [dict(role=r, enabled=True, model_name=r, api_key="offline",
                         base_url=f"http://127.0.0.1:{port}/v1") for r in
                    ("default", "narrator", "state_clerk", "world_director")]
        c.put("/api/config/api-profiles", json={"profiles": profiles}).raise_for_status()
        sid = req(c, "/api/saves", name="发布包离线长测", enable_danmaku=False,
                  current_location="史莱克城", era="douluo_2", current_date="斗罗历12650年6月1日",
                  start_year=12650, enabled_mods=MODS)["id"]
        log("New temporary DB. MODs", MODS, "era douluo_2; danmaku off.", resource_sample())
        backup_folder = db.DB_PATH.parent/"backups"
        costs = []
        start = time.perf_counter()
        for n in range(1, TOTAL+1):
            if MIXED and (n-1)%250==0:switch_routes(c,port,(n-1)//250)
            t = time.perf_counter()
            play(c, sid, n)
            costs.append(time.perf_counter()-t)
            if n == 20:
                path = req(c, "/api/destiny")["paths"][0]
                aid = req(c, f"/api/destiny/saves/{sid}/anchors", turn=10, title="旧渡口",
                          revision=path["revision"])["id"]
            if n % 20 == 0:
                slot = backup_folder / f"save-{sid}-{n//20%3+1}.json"
                assert json.loads(slot.read_bytes())["data"]["save"]["current_turn"] == n
                assert req(c, "/api/campaigns/pending") == []
            if n % 100 == 0 or n in (1,20):
                block = costs[-100:]
                log(n, f"turns {time.perf_counter()-start:.2f}s",
                    f"median={statistics.median(block)*1000:.0f}ms p95={sorted(block)[int(.95*(len(block)-1))]*1000:.0f}ms",
                    f"db={db.DB_PATH.stat().st_size/2**20:.2f}MiB", resource_sample(),
                    "HTTP calls", dict(calls), "TCP ports", len(ports))
        assert calls["narrator"] == calls["clerk"] == TOTAL
        assert len(bodies)==TOTAL
        stats = req(c, "/api/config/model-usage")
        assert len(stats["calls"]) == 200 and stats["clients"] == (3 if MIXED else 2)
        if MIXED:
            log("Protocol totals",dict(protocol_calls))
            # Four configurations, three active HTTP pools each. Leave room for isolated idle reconnects.
            assert len(ports)<=20, ("connection churn",len(ports))
            log("Reused connections across 4 rotations:",len(ports),"TCP ports")
            for kind in PROTOCOLS:
                assert protocol_calls[(kind,"narrator")]==protocol_calls[(kind,"state_clerk")]==250
                assert protocol_calls[(kind,"world_director")]>0
            assert all(abs(x["estimated_cost"]-0.000144)<1e-10 for x in stats["calls"])
        assert all(x["status"]=="stop" and x["reused"] for x in stats["calls"])
        msg = req(c, f"/api/saves/{sid}/messages")
        assert len(msg) == 2*TOTAL
        for m in msg:
            if m["role"] == "assistant":
                assert m["content"] == prose(m["turn_index"]) and m["state_status"] == "done"
        log("All 2000 messages stored.", min(bodies), "to", max(bodies),
            "characters/response;", sum(bodies), "total generated characters.")
        log("Usage window: 200/200 finished with stop on reused clients. Repeated settlement 10/10 idempotent.")
        files = sorted(backup_folder.glob("*.json"))
        snapshots = {json.loads(p.read_bytes())["data"]["save"]["current_turn"]: p for p in files}
        assert sorted(snapshots) == [960,980,1000] and len(files)==3
        log("50/50 scheduled backups OK. Retained", sorted(snapshots),
            "latest", snapshots[1000].stat().st_size, "bytes")
        latest = snapshots[1000].read_bytes()
        reading = f"/api/saves/{sid}/reading"
        assert len(req(c, reading)["chapters"]) == 50
        assert req(c, reading+"?q=第1次行程")["items"][0]["turn"] == 1
        assert req(c, reading+"?favorites=true")["items"][0]["turn"] == 1
        assert req(c, reading+"/1")["content"] == prose(1)
        log("Search, full passage, 50 chapters and early favorite verified.")
    with TestClient(app) as c:
        original = f"/api/saves/{sid}"
        assert req(c, original)["current_turn"] == TOTAL
        r = c.post("/api/campaigns/import", content=latest, headers={"Content-Type":"application/json"})
        assert r.status_code==201, (r.status_code,r.text[:200])
        copy = r.json()["id"]
        assert copy != sid
        base = f"/api/saves/{copy}/"
        assert c.post(base+"rollback", json={"target_turn":985}).status_code == 409
        assert req(c, base+"state")["save"]["current_turn"] == 1000
        req(c, base+"rollback", target_turn=986)
        s = req(c, base+"state")
        assert s["save"]["current_turn"] == 986 and s["character"]["gold_coins"] == 986*7
        play(c, copy, 987)
        assert req(c, original)["current_turn"] == TOTAL
        assert req(c, base+"reading?favorites=true")["items"][0]["turn"] == 1
        branch = req(c, f"/api/destiny/anchors/{aid}/fork", name="远行", cover="月")
        assert branch["current_turn"] == 10
        fork_id = branch["id"]
        play(c, fork_id, 11)
        paths = req(c, "/api/destiny")["paths"]
        assert [x["current_turn"] for x in paths] == [1000,987,11]
        assert paths[-1]["anchor_id"] == aid
        assert len(req(c, f"/api/saves/{fork_id}/messages")) == 22
        log("Retained turn 10 anchor across 980 turns and lifespan restart. Fork at turn 11, restored copy 987.")
        assert c.get(f"/api/campaigns/{sid}/export").content == latest
        assert req(c, "/api/campaigns/pending") == []
        with db.db_session() as con:
            assert con.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            assert con.execute("PRAGMA foreign_key_check").fetchall()==[]
        log("Lifespan restart, re-open, backup import, reject 985, rewind to 986, play to 987,",
            "byte-identical original at 1000, SQLite integrity + foreign keys OK.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions must be enabled.")
    log("Start UTC", dt.datetime.now(dt.timezone.utc).isoformat())
    log("Artifact", ZIP.name, hashlib.sha256(ZIP.read_bytes()).hexdigest())
    log("Bundled ASGI game + loopback HTTP/1.1 only. Mixed protocols:",MIXED)
    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(("127.0.0.1", 0), Endpoint) as server:
        with zipfile.ZipFile(ZIP) as z:
            assert z.testzip() is None
            z.extractall(tmp)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            run(next(Path(tmp).rglob("一键启动.bat")).parent, server.server_port)
        finally:
            server.shutdown()
            worker.join(timeout=3)
    log("PASS", f"{time.perf_counter()-t0:.2f}s")

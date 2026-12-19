"""Run from an empty release using the SDK-free installation API and disposable storage."""

import argparse, hashlib, json, os, shutil, sys, tempfile, zipfile
from pathlib import Path
from fastapi.testclient import TestClient


def digest(web):
    return {
        str(f.relative_to(web)): hashlib.sha256(f.read_bytes()).hexdigest()
        for f in web.rglob("*")
        if f.is_file()
    }


def run(core, packages, count):
    with tempfile.TemporaryDirectory() as temp:
        with zipfile.ZipFile(core) as z:
            assert z.testzip() is None
            z.extractall(temp)
        home = next(Path(temp).glob("*/backend")).parent
        before = digest(home / "web")
        assert before
        os.environ["DOULUO_MODS_DIR"] = str(home / "mods")
        os.environ["PATH"] = str(Path(sys.executable).parent)
        assert not shutil.which("node")
        sys.path.insert(0, str(home / "backend"))
        from app.main import app
        from app import db

        assert db.DB_PATH.resolve().is_relative_to(home)
        with TestClient(app) as c:

            def post(path, data=None, raw=None, **query):
                r = c.post(
                    "/api/" + path, params=query, content=raw, json=data, headers={"X-Douluo": "manage"}
                )
                assert r.is_success, (path, r.status_code, r.text[:200])
                return r.json()

            assert c.get("/api/mods").json() == []
            sid = post("saves", dict(name="离线", current_date="斗罗历12650年1月1日", era="douluo_2"))[
                "id"
            ]
            for i in range(count):
                data = packages[i % len(packages)].read_bytes()
                info = post("extensions/preview", raw=data)
                mid = info["id"]
                rev = info["revision"]
                post("extensions/install", raw=data, revision=rev, consent=rev)
                m = c.get("/api/mods").json()[0]
                assert m["id"] == mid
                if m["ui"]:
                    assert c.get(f"/api/extensions/{mid}/{rev}/frontend/index.js").status_code == 200
                state = post(f"saves/{sid}/mods/enable", dict(mod_id=mid))
                assert mid in state["character"]["mod_states"]
                post(f"saves/{sid}/mods/disable", dict(mod_id=mid))
                post("extensions/uninstall", mid=mid, revision=rev)
                assert c.get("/api/mods").json() == []
                if i % 20 == 19:
                    print(i + 1, "cycles passed", flush=True)
            assert digest(home / "web") == before
            with db.db_session() as conn:
                assert conn.execute("pragma integrity_check").fetchone()[0] == "ok"
                assert not conn.execute("pragma foreign_key_check").fetchall()
        with TestClient(app) as c:
            assert c.get("/api/mods").json() == []
            assert not c.get(f"/api/saves/{sid}/state").json()["save"]["enabled_mods"]
        print(
            "PASS",
            count,
            "cycles",
            len(packages),
            "packages; no Node; SHA-256 unchanged for",
            len(before),
            "web files; SQLite and restart OK",
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser()
    parser.add_argument("core", type=Path)
    parser.add_argument("packages", nargs="+", type=Path)
    parser.add_argument("--count", type=int, default=100)
    args = parser.parse_args()
    run(args.core, args.packages, args.count)

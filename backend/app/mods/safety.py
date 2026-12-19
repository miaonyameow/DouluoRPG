"""Read-only fallback and a single process barrier across streaming responses."""

import json, re, threading
from fastapi import HTTPException
from starlette.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from app.mods import loader
from app.db import db_session


def dependencies(ids, states):
    result = []
    for mid in ids:
        m = loader.current.active.get(mid)
        state = states.get(mid) or {}
        version = state.get("_package_version")
        fmt = state.get("_schema_version", 0)
        error = ""
        if m is None:
            error = "未安装或不可用"
        elif type(fmt) != int or not 0 <= fmt <= m.manifest.state_version:
            error = "存档格式不兼容"
        elif version:
            try:
                if loader.version(version) > loader.version(m.manifest.version):
                    error = "需要较新版本"
            except (TypeError, ValueError):
                error = "版本记录异常"
        if m and not error and fmt < m.manifest.state_version:
            try:
                json.dumps(m.upgrade(state), allow_nan=False)
            except (Exception, SystemExit):
                error = "状态迁移失败，请恢复原版本"
        if m and not error and set(m.manifest.requires) - set(ids):
            error = "缺少前置启用项"
        if m and not error and set(m.manifest.conflicts_with) & set(ids):
            error = "与已启用扩展冲突"
        result.append(dict(id=mid, version=version, state_version=fmt, error=error))
    return result


def check(conn, sid):
    row = conn.execute(
        "SELECT enabled_mods_json,mod_states_json FROM saves JOIN characters ON characters.save_id=saves.id WHERE saves.id=?",
        (sid,),
    ).fetchone()
    if not row or row[0] == "[]":
        return
    issues = [i["id"] for i in dependencies(json.loads(row[0]), json.loads(row[1])) if i["error"]]
    if issues:
        raise HTTPException(409, "存档只读，请恢复扩展或创建本体副本 · " + "、".join(issues))


def writable(sid):
    with db_session() as conn:
        check(conn, sid)


class Guard:
    def __init__(self, app):
        self.app = app
        self.lock = threading.Lock()
        self.editing = False
        self.running = 0

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if (
            scope["type"] != "http"
            or not path.startswith("/api/")
            or scope["method"] in ("GET", "HEAD", "OPTIONS")
        ):
            return await self.app(scope, receive, send)
        update = path.rstrip("/") in {
            "/api/extensions/" + op for op in ("scan", "install", "uninstall", "trust", "revert")
        }
        with self.lock:
            busy = self.editing or update and self.running > 0
            if not busy:
                self.running += 1
                self.editing = update
        if busy:
            return await JSONResponse({"detail": "正在结算或更新扩展，请稍后重试"}, 409)(
                scope, receive, send
            )
        try:
            match = re.match(r"^/api/(?:saves|campaigns)/([0-9]+)/", path)
            if match and not path.endswith("/core-copy"):
                try:
                    await run_in_threadpool(writable, int(match[1]))
                except HTTPException as e:
                    return await JSONResponse({"detail": e.detail}, e.status_code)(scope, receive, send)
            return await self.app(scope, receive, send)
        finally:
            with self.lock:
                self.running -= 1
                if update:
                    self.editing = False

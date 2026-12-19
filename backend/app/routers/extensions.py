import json, os, zipfile
from urllib.parse import urlparse
from fastapi import APIRouter, Request, HTTPException
from starlette.concurrency import run_in_threadpool
from app.mods import install, loader

router = APIRouter(prefix="/api/extensions", tags=["extensions"])


def local(request):
    origin = request.headers.get("origin")
    if (
        request.url.hostname not in {"127.0.0.1", "localhost", "::1", "testserver"}
        or request.headers.get("X-Douluo") != "manage"
        or origin
        and origin not in {"http://127.0.0.1:5173", "http://localhost:5173"}
        and urlparse(origin).netloc != request.url.netloc
    ):
        raise HTTPException(403, "请在本地游戏窗口管理扩展")


@router.get("")
def index():
    return install.inventory()


@router.post("/{op}")
async def manage(op: str, request: Request, mid: str = "", revision: str = "", consent: str = ""):
    local(request)
    data = bytearray()
    if op in ("preview", "install"):
        async for block in request.stream():
            if len(data) + len(block) > install.LIMIT:
                raise HTTPException(413, "压缩包超过上限")
            data.extend(block)

    def run():
        try:
            if op in ("preview", "install"):
                return install.install(data, op == "preview", revision, consent)
            if op == "folder":
                loader.root().mkdir(exist_ok=True, parents=True)
                if os.name == "nt":
                    os.startfile(str(loader.root()))
                return {"folder": str(loader.root())}
            if op == "scan":
                loader.scan()
                return install.inventory()
            return install.change(mid, op, revision)
        except HTTPException:
            raise
        except (
            ValueError,
            TypeError,
            KeyError,
            OSError,
            RuntimeError,
            zipfile.BadZipFile,
            NotImplementedError,
        ) as exc:
            raise HTTPException(422, "无法处理扩展 · " + str(exc)[:260]) from exc

    return await run_in_threadpool(run)

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from app.mods.base import ModStateError
from app.mods.safety import Guard
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.services.model_runtime import model_lifespan
from app.db import PROJECT_ROOT, init_db
from app.mods.registry import discover_mods
from app.routers import extensions, living, campaigns, catalog, chat, config, destiny, memories, mods, presets, reading, saves, world, worldbook
from app.services.worldbook_engine import ensure_seed_worldbook_loaded


def _resolve_static_dir() -> Path | None:
    """Locate built frontend directory (`DOULUO_WEB_DIR`, `<root>/web`, or `<root>/frontend/dist`)."""
    env_dir = os.environ.get("DOULUO_WEB_DIR", "").strip()
    candidates = [
        Path(env_dir) if env_dir else None,
        PROJECT_ROOT / "web",
        PROJECT_ROOT / "frontend" / "dist",
    ]
    for cand in candidates:
        if cand is not None and (cand / "index.html").is_file():
            return cand
    return None


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    ensure_seed_worldbook_loaded()
    discover_mods(force_reload=True)
    async with model_lifespan():
        yield


app = FastAPI(
    title="Douluo AI RPG API",
    version=__version__,
    lifespan=lifespan,
)

from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler

@app.exception_handler(RequestValidationError)
async def redact_invalid_profile(request,exc):
    if request.url.path.startswith("/api/config/"):
        field=".".join(map(str,exc.errors()[0]["loc"][1:]))
        return JSONResponse(status_code=422,content={"detail":"请检查模型设置字段 "+field})
    return await request_validation_exception_handler(request,exc)

@app.exception_handler(ModStateError)
async def unsupported_mod_state(request, exc: ModStateError):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


app.add_middleware(Guard)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(config.router)
app.include_router(catalog.router)
app.include_router(saves.router)
app.include_router(reading.router)
app.include_router(campaigns.router)
app.include_router(destiny.router)
app.include_router(living.router)
app.include_router(chat.router)
app.include_router(memories.router)
app.include_router(world.router)
app.include_router(mods.router)
app.include_router(extensions.router)
app.include_router(presets.router)
app.include_router(worldbook.router)


@app.get("/api/health", tags=["system"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


# Single-process Release static frontend hosting (activates automatically when built web/ or frontend/dist/ exists)
_STATIC_DIR = _resolve_static_dir()
if _STATIC_DIR is not None:
    _ASSETS_DIR = _STATIC_DIR / "assets"
    if _ASSETS_DIR.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_ASSETS_DIR)), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="API endpoint not found")
        root = _STATIC_DIR.resolve()
        candidate = (root / full_path).resolve()
        if full_path and candidate.is_relative_to(root) and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(_STATIC_DIR / "index.html")

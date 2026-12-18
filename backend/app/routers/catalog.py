from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Query

from app.services.catalog_service import (
    ERA_DEFAULT_YEAR,
    ERA_YEAR_BOUNDS,
    get_naming_guide,
    list_martial_souls,
    list_special_talents,
    list_timeline_catalog,
)

from app.services.style_presets import WRITING_STYLE_PRESETS

router = APIRouter(prefix="/api/catalog", tags=["catalog"])


@router.get("/martial-souls")
def get_martial_souls_catalog(
    era: str | None = Query(default=None),
    quality: str | None = Query(default=None),
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> dict[str, Any]:
    items = list_martial_souls(era=era, quality=quality, category=category, q=q)
    return {"items": items, "total": len(items)}


@router.get("/special-talents")
def get_special_talents_catalog(
    category: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> dict[str, Any]:
    items = list_special_talents(category=category, q=q)
    return {"items": items, "total": len(items)}


@router.get("/timeline")
def get_timeline_catalog(
    era: str = Query(default="douluo_1"),
    tier: str = Query(default="major"),
) -> dict[str, Any]:
    items = list_timeline_catalog(era=era, tier=tier)
    lo, hi = ERA_YEAR_BOUNDS.get(era, (2630, 2665))
    return {
        "era": era,
        "default_year": ERA_DEFAULT_YEAR.get(era, 2637),
        "min_year": lo,
        "max_year": hi,
        "items": items,
        "total": len(items),
    }


@router.get("/naming-guide")
def get_soul_naming_guide() -> dict[str, Any]:
    return get_naming_guide()


@router.get("/writing-styles")
def get_writing_styles_catalog() -> dict[str, Any]:
    return {"items": [p.model_dump() for p in WRITING_STYLE_PRESETS]}

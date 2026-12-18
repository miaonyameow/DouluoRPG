from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.db import DATA_DIR

MARTIAL_SOULS_PATH = DATA_DIR / "seed_martial_souls.json"
SPECIAL_TALENTS_PATH = DATA_DIR / "seed_special_talents.json"
NAMING_GUIDE_PATH = DATA_DIR / "seed_soul_naming_guide.json"
MAJOR_EVENTS_PATH = DATA_DIR / "seed_world_events.json"
MINOR_EVENTS_PATH = DATA_DIR / "seed_minor_events.json"

ERA_DEFAULT_YEAR: dict[str, int] = {
    "douluo_1": 2637,
    "douluo_2": 12650,
    "douluo_3": 22650,
}

ERA_YEAR_BOUNDS: dict[str, tuple[int, int]] = {
    "douluo_1": (2630, 2665),
    "douluo_2": (12640, 12675),
    "douluo_3": (22640, 22680),
}


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def extract_year_from_date(date_text: str, era: str = "douluo_1") -> int | None:
    """Extract numeric Douluo calendar year (e.g. 2637 / 12650 / 22650) from a date label."""
    if not date_text:
        return ERA_DEFAULT_YEAR.get(era)
    m = re.search(r"(\d{4,5})\s*年", date_text)
    if m:
        return int(m.group(1))
    m2 = re.search(r"(\d{4,5})", date_text)
    if m2:
        return int(m2.group(1))
    return ERA_DEFAULT_YEAR.get(era)


def extract_month_from_date(date_text: str) -> int | None:
    if not date_text:
        return None
    m = re.search(r"(\d{1,2})\s*月", date_text)
    if m:
        val = int(m.group(1))
        if 1 <= val <= 12:
            return val
    return None


def list_martial_souls(
    *,
    era: str | None = None,
    quality: str | None = None,
    category: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    items = _load_json(MARTIAL_SOULS_PATH, [])
    if not isinstance(items, list):
        return []

    out: list[dict[str, Any]] = []
    q_low = (q or "").strip().lower()
    for item in items:
        if not isinstance(item, dict):
            continue
        if era and era != "all":
            tags = item.get("era_tags") or []
            if tags and era not in tags:
                continue
        if quality and quality != "all":
            if str(item.get("quality_grade", "")).upper() != quality.upper():
                continue
        if category and category != "all":
            if str(item.get("category", "")) != category:
                continue
        if q_low:
            hay = " ".join(
                [
                    str(item.get("name", "")),
                    str(item.get("type", "")),
                    str(item.get("traits", "")),
                    str(item.get("description", "")),
                    " ".join(item.get("attributes") or []),
                    " ".join(item.get("notable_users") or []),
                ]
            ).lower()
            if q_low not in hay:
                continue
        out.append(item)
    return out


def list_special_talents(
    *,
    category: str | None = None,
    q: str | None = None,
) -> list[dict[str, Any]]:
    items = _load_json(SPECIAL_TALENTS_PATH, [])
    if not isinstance(items, list):
        return []
    out: list[dict[str, Any]] = []
    q_low = (q or "").strip().lower()
    for item in items:
        if not isinstance(item, dict):
            continue
        if category and category != "all":
            if str(item.get("category", "")) != category:
                continue
        if q_low:
            hay = " ".join(
                [
                    str(item.get("name", "")),
                    str(item.get("category", "")),
                    str(item.get("source", "")),
                    str(item.get("desc", "")),
                ]
            ).lower()
            if q_low not in hay:
                continue
        out.append(item)
    return out


def get_naming_guide() -> dict[str, Any]:
    data = _load_json(NAMING_GUIDE_PATH, {})
    return data if isinstance(data, dict) else {}


def list_timeline_catalog(
    *,
    era: str = "douluo_1",
    tier: str = "all",
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    if tier in ("all", "major"):
        majors = _load_json(MAJOR_EVENTS_PATH, [])
        for ev in majors:
            if isinstance(ev, dict) and ev.get("era") == era:
                copy = dict(ev)
                copy.setdefault("event_tier", "major")
                results.append(copy)
    if tier in ("all", "minor"):
        minors = _load_json(MINOR_EVENTS_PATH, [])
        for ev in minors:
            if isinstance(ev, dict) and ev.get("era") == era:
                copy = dict(ev)
                copy.setdefault("event_tier", "minor")
                results.append(copy)

    results.sort(
        key=lambda e: (
            int(e.get("year") or 99999),
            int(e.get("month") or 1),
            0 if e.get("event_tier") == "major" else 1,
            int(e.get("chapter_start_seq") or 0),
        )
    )
    return results

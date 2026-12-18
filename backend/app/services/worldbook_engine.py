from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from app.mods.registry import apply_aliases, canon_aliases
from app.db import DATA_DIR, db_session
from app.schemas.world import TriggeredWorldbookMeta, WorldbookEntryResponse

SEED_WORLDBOOK_PATH = DATA_DIR / "seed_worldbook.json"


def estimate_tokens(text: str) -> int:
    """Fast heuristic token estimator: CJK ~1.6 tokens/char, ASCII/other ~0.35 tokens/char."""
    if not text:
        return 0
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff" or "\u3000" <= ch <= "\u303f" or "\uff00" <= ch <= "\uffef")
    other = len(text) - cjk
    return max(1, int(cjk * 1.6 + other * 0.35))


def row_to_worldbook_entry(row: sqlite3.Row) -> WorldbookEntryResponse:
    try:
        kws = json.loads(row["keywords_json"] or "[]")
        if not isinstance(kws, list):
            kws = []
    except json.JSONDecodeError:
        kws = []
    return WorldbookEntryResponse(
        id=int(row["id"]),
        save_id=int(row["save_id"]) if row["save_id"] is not None else None,
        layer=row["layer"],
        era_scope=row["era_scope"],
        era_visibility=row["era_visibility"],
        title=row["title"],
        keywords=[str(k).strip() for k in kws if str(k).strip()],
        content=row["content"],
        enabled=bool(row["enabled"]),
        priority=int(row["priority"]),
    )


def ensure_seed_worldbook_loaded(force_reseed: bool = False) -> int:
    """
    Ensure global (save_id IS NULL) Douluo skeleton worldbook entries exist in SQLite.
    Loads from data/seed_worldbook.json if present. Idempotent and non-destructive to saves.
    """
    if not SEED_WORLDBOOK_PATH.exists():
        return 0

    with db_session() as conn:
        raw = json.loads(SEED_WORLDBOOK_PATH.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return 0

        existing_by_title = {
            r["title"]: r["id"]
            for r in conn.execute("SELECT id, title FROM worldbook_entries WHERE save_id IS NULL")
        }
        # Always admit newly added seed entries without overwriting user-edited existing entries
        # unless force_reseed is True.

        inserted = 0
        for item in raw:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            content = str(item.get("content") or "").strip()
            if not title or not content:
                continue
            layer = str(item.get("layer") or "dynamic")
            if layer not in ("universe", "era", "dynamic"):
                layer = "dynamic"
            era_scope = str(item.get("era_scope") or "all")
            era_visibility = str(item.get("era_visibility") or "public")
            if era_visibility not in ("public", "hidden_in_d1_d2", "secret_truth"):
                era_visibility = "public"
            keywords = item.get("keywords") if isinstance(item.get("keywords"), list) else []
            priority = int(item.get("priority") or 100)
            enabled = 1 if item.get("enabled", True) else 0

            if title in existing_by_title:
                if force_reseed:
                    conn.execute(
                        """
                        UPDATE worldbook_entries
                        SET layer = ?, era_scope = ?, era_visibility = ?, keywords_json = ?,
                            content = ?, priority = ?, enabled = ?
                        WHERE id = ?
                        """,
                        (
                            layer,
                            era_scope,
                            era_visibility,
                            json.dumps(keywords, ensure_ascii=False),
                            content,
                            priority,
                            enabled,
                            existing_by_title[title],
                        ),
                    )
                    inserted += 1
            else:
                conn.execute(
                    """
                    INSERT INTO worldbook_entries (
                        save_id, layer, era_scope, era_visibility, title,
                        keywords_json, content, enabled, priority
                    ) VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        layer,
                        era_scope,
                        era_visibility,
                        title,
                        json.dumps(keywords, ensure_ascii=False),
                        content,
                        enabled,
                        priority,
                    ),
                )
                inserted += 1
        return inserted


def _era_matches(entry_era_scope: str, current_era: str) -> bool:
    scopes = [s.strip() for s in entry_era_scope.split(",") if s.strip()]
    return "all" in scopes or current_era in scopes


def _format_visibility_directive(visibility: str, current_era: str) -> str:
    if visibility == "secret_truth":
        return "【后台隐秘真相：主角与普通NPC当前不知情，严禁直接剧透或由低阶NPC说破】"
    if visibility == "hidden_in_d1_d2" and current_era in ("douluo_1", "douluo_2"):
        return "【时代隐秘暗线：本时代普通人与常规势力不知情，严禁提前泄密】"
    return ""


def retrieve_worldbook_for_prompt(
    conn: sqlite3.Connection,
    *,
    save_id: int,
    era: str,
    scan_text: str,
    token_budget: int = 3800,
    enabled_mods: list[str] | None = None,
) -> tuple[str, list[TriggeredWorldbookMeta]]:
    """
    Three-layer Douluo Worldbook retrieval:
      1. Merge global (save_id IS NULL) + save-specific (save_id = ?) enabled entries.
         Save-specific entries override global entries with the same title.
      2. Filter by era_scope (`all` or matching `era`).
      3. Select:
         - `universe`: always active
         - `era`: always active for matching era
         - `dynamic`: triggered when any keyword (or stripped title) matches `scan_text`
           (recent 3 turns + current input + current location + scene summary)
      4. Respect `priority` ordering and `token_budget`, attaching `era_visibility` anti-spoiler headers.
    """
    rows = conn.execute(
        """
        SELECT * FROM worldbook_entries
        WHERE (save_id IS NULL OR save_id = ?) AND enabled = 1
        ORDER BY CASE WHEN save_id IS NOT NULL THEN 0 ELSE 1 END, priority ASC, id ASC
        """,
        (save_id,),
    ).fetchall()

    # Deduplicate by title (save-specific wins over global)
    merged: list[WorldbookEntryResponse] = []
    seen_titles: set[str] = set()
    for r in rows:
        entry = row_to_worldbook_entry(r)
        if entry.title in seen_titles:
            continue
        seen_titles.add(entry.title)
        if not _era_matches(entry.era_scope, era):
            continue
        merged.append(entry)

    # Split into layers
    universe_entries = [e for e in merged if e.layer == "universe"]
    era_entries = [e for e in merged if e.layer == "era"]
    dynamic_entries = [e for e in merged if e.layer == "dynamic"]

    universe_entries.sort(key=lambda e: (e.priority, e.id))
    era_entries.sort(key=lambda e: (e.priority, e.id))

    # Match dynamic entries by keywords (and save-specific secret_truth dynamic entries with empty keywords stay active)
    aliases = canon_aliases(enabled_mods, era)
    scan_lower = scan_text.lower()
    for original, alias in aliases.items():
        if alias.lower() in scan_lower:
            scan_lower += "\n" + original.lower()
    matched_dynamic: list[tuple[WorldbookEntryResponse, list[str]]] = []
    for e in dynamic_entries:
        hits: list[str] = []
        if e.keywords:
            for kw in e.keywords:
                if len(kw) >= 2 and kw.lower() in scan_lower:
                    hits.append(kw)
        elif e.save_id is not None:
            # Save-specific custom/secret entries without keywords are always included
            hits = ["[存档专属常驻]"]

        # Also allow title suffix after "：" to trigger (e.g. "核心人物：独孤博" -> "独孤博")
        if not hits and "：" in e.title:
            core_name = e.title.split("：", 1)[1].strip()
            if len(core_name) >= 2 and core_name.lower() in scan_lower:
                hits.append(core_name)

        if hits:
            matched_dynamic.append((e, hits))

    matched_dynamic.sort(key=lambda pair: (0 if pair[0].save_id is not None else 1, pair[0].priority, -len(pair[1]), pair[0].id))

    # Assemble within token_budget
    used_tokens = 0
    sections_by_layer: dict[str, list[str]] = {"universe": [], "era": [], "dynamic": []}
    triggered_meta: list[TriggeredWorldbookMeta] = []

    def try_add(
        entry: WorldbookEntryResponse,
        matched_kws: list[str],
        *,
        cap: int | None = None,
    ) -> bool:
        nonlocal used_tokens
        directive = _format_visibility_directive(entry.era_visibility, era)
        title_txt = entry.title
        content_txt = entry.content.strip()
        if entry.save_id is None:
            title_txt = apply_aliases(title_txt, aliases)
            content_txt = apply_aliases(content_txt, aliases)
        header = f"### {title_txt}" + (f" {directive}" if directive else "")
        block = f"{header}\n{content_txt}"
        tok = estimate_tokens(block)
        limit = min(token_budget, cap) if cap is not None else token_budget
        # Include section titles, newlines and rounding when checking the cap.
        cost = tok + 2 + (0 if sections_by_layer[entry.layer] else 30)
        if used_tokens + cost > limit:
            return False
        used_tokens += cost
        sections_by_layer[entry.layer].append(block)
        triggered_meta.append(
            TriggeredWorldbookMeta(
                id=entry.id,
                layer=entry.layer,
                title=entry.title,
                era_visibility=entry.era_visibility,
                matched_keywords=matched_kws,
                estimated_tokens=tok,
            )
        )
        return True

    # Fair layer allocation so static universe rules NEVER starve turn-triggered dynamic entries:
    # 1. Era overview first (when it fits)
    for e in era_entries:
        try_add(e, ["[时代常驻]"])

    # 2. Reserve up to 45% of total budget for turn-triggered dynamic entries (highest relevance!)
    dynamic_cap = used_tokens + int(token_budget * 0.45)
    deferred_dynamic: list[tuple[WorldbookEntryResponse, list[str]]] = []
    for e, kws in matched_dynamic:
        added = try_add(e, kws, cap=dynamic_cap)
        if not added:
            deferred_dynamic.append((e, kws))

    # 3. Fill universe core rules with remaining budget
    for e in universe_entries:
        try_add(e, ["[宇宙常驻]"])

    # 4. If budget still remains, admit deferred dynamic entries
    for e, kws in deferred_dynamic:
        try_add(e, kws)

    out_parts: list[str] = []
    if sections_by_layer["era"]:
        out_parts.append("【当前时代总纲】\n" + "\n\n".join(sections_by_layer["era"]))
    if sections_by_layer["universe"]:
        out_parts.append("【斗罗宇宙底层法则】\n" + "\n\n".join(sections_by_layer["universe"]))
    if sections_by_layer["dynamic"]:
        out_parts.append("【本轮触发的动态世界书词条】\n" + "\n\n".join(sections_by_layer["dynamic"]))

    return "\n\n".join(out_parts), triggered_meta

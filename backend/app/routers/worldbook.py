from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Response

from app.mods.safety import check
from app.db import db_session
from app.schemas.world import (
    WorldbookBulkImportRequest,
    WorldbookBulkImportResponse,
    WorldbookEntryCreate,
    WorldbookEntryResponse,
    WorldbookEntryUpdate,
)
from app.services.lore_db import (
    DEFAULT_LORE_DB_PATH,
    get_entity_card,
    get_lore_stats,
    match_entities_in_text,
    search_canon_passages,
)
from app.services.worldbook_engine import (
    ensure_seed_worldbook_loaded,
    row_to_worldbook_entry,
)

router = APIRouter(prefix="/api/worldbook", tags=["worldbook"])


@router.get("", response_model=list[WorldbookEntryResponse])
def list_worldbook_entries(
    save_id: int | None = Query(default=None, description="为空返回全局库，传 save_id 返回全局+该存档专属合并视图"),
    scope: str = Query(default="merged", description="global | save_only | merged"),
    layer: str | None = Query(default=None),
    era_scope: str | None = Query(default=None),
    q: str | None = Query(default=None),
) -> list[WorldbookEntryResponse]:
    with db_session() as conn:
        clauses: list[str] = []
        params: list[Any] = []

        if scope == "global" or save_id is None:
            clauses.append("save_id IS NULL")
        elif scope == "save_only":
            clauses.append("save_id = ?")
            params.append(save_id)
        else:
            clauses.append("(save_id IS NULL OR save_id = ?)")
            params.append(save_id)

        if layer and layer in ("universe", "era", "dynamic"):
            clauses.append("layer = ?")
            params.append(layer)

        if era_scope and era_scope != "all":
            clauses.append("(era_scope = 'all' OR era_scope LIKE ?)")
            params.append(f"%{era_scope}%")

        if q and q.strip():
            like = f"%{q.strip()}%"
            clauses.append("(title LIKE ? OR keywords_json LIKE ? OR content LIKE ?)")
            params.extend([like, like, like])

        where_sql = " AND ".join(clauses) if clauses else "1=1"
        rows = conn.execute(
            f"""
            SELECT * FROM worldbook_entries
            WHERE {where_sql}
            ORDER BY CASE WHEN save_id IS NOT NULL THEN 0 ELSE 1 END,
                     CASE layer WHEN 'era' THEN 0 WHEN 'universe' THEN 1 ELSE 2 END,
                     priority ASC, id ASC
            """,
            params,
        ).fetchall()

    return [row_to_worldbook_entry(r) for r in rows]


@router.post("", response_model=WorldbookEntryResponse, status_code=201)
def create_worldbook_entry(payload: WorldbookEntryCreate) -> WorldbookEntryResponse:
    with db_session() as conn:
        if payload.save_id is not None:
            check(conn,payload.save_id)
            exists = conn.execute("SELECT 1 FROM saves WHERE id = ?", (payload.save_id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="目标存档不存在")
        cur = conn.execute(
            """
            INSERT INTO worldbook_entries (
                save_id, layer, era_scope, era_visibility, title,
                keywords_json, content, enabled, priority
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.save_id,
                payload.layer,
                payload.era_scope,
                payload.era_visibility,
                payload.title.strip(),
                json.dumps([k.strip() for k in payload.keywords if k.strip()], ensure_ascii=False),
                payload.content.strip(),
                1 if payload.enabled else 0,
                payload.priority,
            ),
        )
        row = conn.execute("SELECT * FROM worldbook_entries WHERE id = ?", (cur.lastrowid,)).fetchone()
    return row_to_worldbook_entry(row)


@router.put("/{entry_id}", response_model=WorldbookEntryResponse)
def update_worldbook_entry(entry_id: int, payload: WorldbookEntryUpdate) -> WorldbookEntryResponse:
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM worldbook_entries WHERE id = ?", (entry_id,)).fetchone()
        if existing is None:
            raise HTTPException(status_code=404, detail="世界书词条不存在")

        if existing["save_id"]:check(conn,existing["save_id"])
        new_layer = payload.layer if payload.layer is not None else existing["layer"]
        new_era = payload.era_scope if payload.era_scope is not None else existing["era_scope"]
        new_vis = payload.era_visibility if payload.era_visibility is not None else existing["era_visibility"]
        new_title = payload.title.strip() if payload.title is not None else existing["title"]
        new_kws = (
            json.dumps([k.strip() for k in payload.keywords if k.strip()], ensure_ascii=False)
            if payload.keywords is not None
            else existing["keywords_json"]
        )
        new_content = payload.content.strip() if payload.content is not None else existing["content"]
        new_enabled = (1 if payload.enabled else 0) if payload.enabled is not None else int(existing["enabled"])
        new_priority = payload.priority if payload.priority is not None else int(existing["priority"])

        conn.execute(
            """
            UPDATE worldbook_entries
            SET layer = ?, era_scope = ?, era_visibility = ?, title = ?,
                keywords_json = ?, content = ?, enabled = ?, priority = ?
            WHERE id = ?
            """,
            (new_layer, new_era, new_vis, new_title, new_kws, new_content, new_enabled, new_priority, entry_id),
        )
        row = conn.execute("SELECT * FROM worldbook_entries WHERE id = ?", (entry_id,)).fetchone()
    return row_to_worldbook_entry(row)


@router.delete("/{entry_id}", status_code=204)
def delete_worldbook_entry(entry_id: int) -> Response:
    with db_session() as conn:
        existing=conn.execute("SELECT save_id FROM worldbook_entries WHERE id=?",(entry_id,)).fetchone()
        if existing and existing[0]:check(conn,existing[0])
        cur = conn.execute("DELETE FROM worldbook_entries WHERE id = ?", (entry_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="世界书词条不存在")
    return Response(status_code=204)


@router.post("/import", response_model=WorldbookBulkImportResponse)
def bulk_import_worldbook(payload: WorldbookBulkImportRequest) -> WorldbookBulkImportResponse:
    imported = 0
    updated = 0
    with db_session() as conn:
        if payload.save_id is not None:
            check(conn,payload.save_id)
            exists = conn.execute("SELECT 1 FROM saves WHERE id = ?", (payload.save_id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="目标存档不存在")

        if payload.replace_existing:
            if payload.save_id is None:
                conn.execute("DELETE FROM worldbook_entries WHERE save_id IS NULL")
            else:
                conn.execute("DELETE FROM worldbook_entries WHERE save_id = ?", (payload.save_id,))

        if payload.save_id is None:
            existing_rows = conn.execute("SELECT id, title FROM worldbook_entries WHERE save_id IS NULL").fetchall()
        else:
            existing_rows = conn.execute(
                "SELECT id, title FROM worldbook_entries WHERE save_id = ?",
                (payload.save_id,),
            ).fetchall()
        existing_map = {r["title"]: int(r["id"]) for r in existing_rows}

        for entry in payload.entries:
            title = entry.title.strip()
            kw_json = json.dumps([k.strip() for k in entry.keywords if k.strip()], ensure_ascii=False)
            if title in existing_map:
                conn.execute(
                    """
                    UPDATE worldbook_entries
                    SET layer = ?, era_scope = ?, era_visibility = ?, keywords_json = ?,
                        content = ?, enabled = ?, priority = ?
                    WHERE id = ?
                    """,
                    (
                        entry.layer,
                        entry.era_scope,
                        entry.era_visibility,
                        kw_json,
                        entry.content.strip(),
                        1 if entry.enabled else 0,
                        entry.priority,
                        existing_map[title],
                    ),
                )
                updated += 1
            else:
                cur = conn.execute(
                    """
                    INSERT INTO worldbook_entries (
                        save_id, layer, era_scope, era_visibility, title,
                        keywords_json, content, enabled, priority
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        payload.save_id,
                        entry.layer,
                        entry.era_scope,
                        entry.era_visibility,
                        title,
                        kw_json,
                        entry.content.strip(),
                        1 if entry.enabled else 0,
                        entry.priority,
                    ),
                )
                existing_map[title] = int(cur.lastrowid)
                imported += 1

    return WorldbookBulkImportResponse(imported=imported, updated=updated, total=imported + updated)


@router.get("/export")
def export_worldbook(
    save_id: int | None = Query(default=None),
    scope: str = Query(default="global"),
) -> dict[str, Any]:
    entries = list_worldbook_entries(
        save_id=save_id,
        scope=scope,
        layer=None,
        era_scope=None,
        q=None,
    )
    return {
        "count": len(entries),
        "entries": [
            {
                "layer": e.layer,
                "era_scope": e.era_scope,
                "era_visibility": e.era_visibility,
                "title": e.title,
                "keywords": e.keywords,
                "content": e.content,
                "enabled": e.enabled,
                "priority": e.priority,
            }
            for e in entries
        ],
    }


@router.post("/reseed")
def reseed_worldbook() -> dict[str, int]:
    count = ensure_seed_worldbook_loaded(force_reseed=True)
    return {"seeded": count}


@router.get("/lore-search")
def search_canon_lore(
    q: str = Query(..., min_length=1),
    era: str = Query(default="all"),
    max_progress: float = Query(default=100.0, ge=0.0, le=100.0),
    include_secrets: bool = Query(default=False),
    limit: int = Query(default=5, ge=1, le=12),
) -> dict[str, Any]:
    """Query the 18M-char Douluo canon knowledge base (data/douluo_lore.db) directly."""
    if not DEFAULT_LORE_DB_PATH.exists():
        return {
            "available": False,
            "entities": [],
            "passages": [],
            "stats": None,
        }

    exact = get_entity_card(q, era_key=era, max_progress_pct=max_progress, include_secrets=include_secrets)
    matched = match_entities_in_text(q, era_key=era, max_progress_pct=max_progress, include_secrets=include_secrets, limit=5)
    entities: list[dict[str, Any]] = []
    seen_ids: set[int] = set()
    for item in ([exact] if exact else []) + matched:
        if item and item["id"] not in seen_ids:
            seen_ids.add(item["id"])
            entities.append(item)

    passages = search_canon_passages(
        q,
        era_key=None if era == "all" else era,
        max_progress_pct=max_progress,
        limit=limit,
    )
    return {
        "available": True,
        "entities": entities,
        "passages": passages,
        "stats": get_lore_stats(),
    }

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_LORE_DB_PATH = PROJECT_ROOT / "data" / "douluo_lore.db"

# Era hierarchy for anti-spoiler ordering (higher era cannot leak into earlier era)
ERA_ORDER_MAP: dict[str, float] = {
    "douluo_1": 1.0,
    "douluo_2": 2.0,
    "god_realm": 3.5,
    "douluo_3": 3.0,
    "douluo_4": 4.5,
}


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path or DEFAULT_LORE_DB_PATH
    if not target.exists():
        raise FileNotFoundError(
            f"Lore database not found at {target}. Run `python scripts/build_lore_db.py` first."
        )
    conn = sqlite3.connect(f"file:{target}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _era_matches(era_scope_str: str, target_era: str | None) -> bool:
    if not target_era or target_era == "all":
        return True
    scopes = [s.strip() for s in era_scope_str.split(",") if s.strip()]
    return "all" in scopes or target_era in scopes


def _visibility_allowed(visibility: str, target_era: str | None, include_secrets: bool) -> bool:
    if include_secrets:
        return True
    if visibility == "secret_truth":
        return False
    if visibility == "hidden_in_d1_d2" and target_era in ("douluo_1", "douluo_2"):
        return False
    return True


def _sanitize_fts_term(term: str) -> str:
    """Wrap term in double quotes for safe SQLite FTS5 trigram matching."""
    cleaned = term.replace('"', "").strip()
    return f'"{cleaned}"'


def get_lore_stats(db_path: Path | None = None) -> dict[str, Any]:
    conn = _connect(db_path)
    try:
        books = [dict(r) for r in conn.execute("SELECT code, title, era_key, chapter_count, char_count FROM books ORDER BY era_order")]
        counts = {}
        for tbl in ("story_arcs", "chapters", "chunks", "world_rules", "entities", "entity_mentions", "entity_relations", "timeline_events"):
            counts[tbl] = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        return {"books": books, "counts": counts}
    finally:
        conn.close()


def get_world_rules(
    era_key: str | None = None,
    include_secrets: bool = False,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM world_rules ORDER BY layer DESC, priority ASC, id ASC"
        ).fetchall()
        results = []
        for r in rows:
            if not _era_matches(r["era_scope"], era_key):
                continue
            if not _visibility_allowed(r["era_visibility"], era_key, include_secrets):
                continue
            item = dict(r)
            item["keywords"] = json.loads(item.pop("keywords_json"))
            results.append(item)
        return results
    finally:
        conn.close()


def get_entity_card(
    name_or_alias: str,
    era_key: str | None = None,
    max_progress_pct: float = 100.0,
    include_secrets: bool = False,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    conn = _connect(db_path)
    try:
        q = name_or_alias.strip()
        row = conn.execute(
            "SELECT * FROM entities WHERE canonical_name = ?",
            (q,),
        ).fetchone()
        if row is None:
            for cand in conn.execute("SELECT * FROM entities"):
                aliases = json.loads(cand["aliases_json"])
                if q in aliases or q in cand["canonical_name"]:
                    row = cand
                    break
        if row is None:
            return None

        if not _visibility_allowed(row["era_visibility"], era_key, include_secrets):
            return None

        eid = row["id"]
        aliases = json.loads(row["aliases_json"])
        souls = json.loads(row["martial_souls_json"])
        snapshots = json.loads(row["stage_snapshots_json"])

        # Filter stage snapshots by progress_pct to prevent late-game spoilers
        filtered_snapshots = []
        for s in snapshots:
            pr = s.get("progress_range") or [0, 100]
            if pr[0] <= max_progress_pct:
                filtered_snapshots.append(s)

        # Fetch relations
        rels = []
        rel_rows = conn.execute(
            """
            SELECT r.relation_type, r.era_scope, r.description, r.spoiler_level,
                   e1.canonical_name AS src_name, e2.canonical_name AS dst_name
            FROM entity_relations r
            JOIN entities e1 ON e1.id = r.source_entity_id
            JOIN entities e2 ON e2.id = r.target_entity_id
            WHERE r.source_entity_id = ? OR r.target_entity_id = ?
            """,
            (eid, eid),
        ).fetchall()
        for rr in rel_rows:
            if not _era_matches(rr["era_scope"], era_key):
                continue
            if not include_secrets:
                if rr["spoiler_level"] == "secret_truth":
                    continue
                if rr["spoiler_level"] == "late_game" and max_progress_pct < 65:
                    continue
                if rr["spoiler_level"] == "mid_game" and max_progress_pct < 30:
                    continue
            rels.append(dict(rr))

        # Fetch book appearance summary
        book_stats = [
            dict(r)
            for r in conn.execute(
                """
                SELECT b.code AS book_code, b.title AS book_title,
                       MIN(m.chapter_seq) AS first_seq,
                       SUM(m.mention_count) AS mentions,
                       COUNT(*) AS chapter_hits
                FROM entity_mentions m
                JOIN books b ON b.id = m.book_id
                WHERE m.entity_id = ?
                GROUP BY b.id
                ORDER BY b.era_order
                """,
                (eid,),
            ).fetchall()
        ]

        return {
            "id": eid,
            "canonical_name": row["canonical_name"],
            "entity_type": row["entity_type"],
            "era_scope": row["era_scope"],
            "era_visibility": row["era_visibility"],
            "aliases": aliases,
            "faction": row["faction"],
            "martial_souls": souls,
            "power_profile": row["power_profile"],
            "personality_anchor": row["personality_anchor"],
            "description": row["description"],
            "stage_snapshots": filtered_snapshots,
            "first_book_code": row["first_book_code"],
            "first_chapter_seq": row["first_chapter_seq"],
            "mention_count": row["mention_count"],
            "relations": rels,
            "book_appearances": book_stats,
        }
    finally:
        conn.close()


def match_entities_in_text(
    query_text: str,
    era_key: str | None = None,
    max_progress_pct: float = 100.0,
    include_secrets: bool = False,
    limit: int = 6,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Find all structured entities mentioned by canonical name or alias inside `query_text`."""
    conn = _connect(db_path)
    try:
        rows = conn.execute("SELECT id, canonical_name, aliases_json, era_scope, era_visibility, priority FROM entities ORDER BY priority, id").fetchall()
        matched_names: list[str] = []
        for r in rows:
            if not _era_matches(r["era_scope"], era_key):
                continue
            if not _visibility_allowed(r["era_visibility"], era_key, include_secrets):
                continue
            terms = [r["canonical_name"]] + [a for a in json.loads(r["aliases_json"]) if len(a) >= 2]
            if any(t in query_text for t in terms):
                matched_names.append(r["canonical_name"])
                if len(matched_names) >= limit:
                    break
    finally:
        conn.close()

    cards = []
    for name in matched_names:
        card = get_entity_card(
            name,
            era_key=era_key,
            max_progress_pct=max_progress_pct,
            include_secrets=include_secrets,
            db_path=db_path,
        )
        if card:
            cards.append(card)
    return cards


def get_timeline_events(
    era_key: str | None = None,
    max_progress_pct: float = 100.0,
    include_future: bool = True,
    limit: int = 12,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    conn = _connect(db_path)
    try:
        clauses = []
        params: list[Any] = []
        if era_key and era_key != "all":
            clauses.append("era_key = ?")
            params.append(era_key)
        if not include_future:
            clauses.append("progress_pct <= ?")
            params.append(max_progress_pct)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(
            f"SELECT * FROM timeline_events {where_sql} ORDER BY era_key, event_order LIMIT ?",
            (*params, limit),
        ).fetchall()

        results = []
        for r in rows:
            d = dict(r)
            d["key_actors"] = json.loads(d.pop("key_actors_json"))
            d["prerequisites"] = json.loads(d.pop("prerequisites_json"))
            results.append(d)
        return results
    finally:
        conn.close()


def search_canon_passages(
    query: str,
    era_key: str | None = None,
    book_code: str | None = None,
    max_progress_pct: float = 100.0,
    limit: int = 5,
    db_path: Path | None = None,
) -> list[dict[str, Any]]:
    """
    Search exact canon novel passages using FTS5 trigram index (or LIKE for 1-2 char terms),
    strictly filtered by era_key/book_code and progress_pct to prevent spoilers.
    """
    terms = [t.strip() for t in re.split(r"[\s,，、]+", query.strip()) if t.strip()]
    if not terms:
        return []

    conn = _connect(db_path)
    try:
        filters = ["c.progress_pct <= ?"]
        params: list[Any] = [max_progress_pct]

        if book_code:
            filters.append("b.code = ?")
            params.append(book_code)
        elif era_key and era_key != "all":
            # Allow current era + earlier eras? Usually strict era_key keeps D1/D2/D3/D4 cleanly isolated
            filters.append("c.era_key = ?")
            params.append(era_key)

        trigram_terms = [t for t in terms if len(t) >= 3]
        short_terms = [t for t in terms if len(t) < 3]

        if trigram_terms:
            fts_query = " AND ".join(_sanitize_fts_term(t) for t in trigram_terms)
            for st in short_terms:
                filters.append("c.text LIKE ?")
                params.append(f"%{st}%")
            where_sql = " AND ".join(filters)
            sql = f"""
                SELECT c.id AS chunk_id, b.code AS book_code, b.title AS book_title,
                       ch.seq AS chapter_seq, ch.title AS chapter_title,
                       c.progress_pct, c.text, c.mentioned_entities_json,
                       bm25(chunks_fts) AS rank_score
                FROM chunks_fts
                JOIN chunks c ON c.id = chunks_fts.rowid
                JOIN books b ON b.id = c.book_id
                JOIN chapters ch ON ch.id = c.chapter_id
                WHERE chunks_fts MATCH ? AND {where_sql}
                ORDER BY rank_score ASC
                LIMIT ?
            """
            rows = conn.execute(sql, (fts_query, *params, limit)).fetchall()
        else:
            # 1-2 character terms cannot use trigram FTS directly; fallback to filtered LIKE
            for st in short_terms:
                filters.append("c.text LIKE ?")
                params.append(f"%{st}%")
            where_sql = " AND ".join(filters)
            sql = f"""
                SELECT c.id AS chunk_id, b.code AS book_code, b.title AS book_title,
                       ch.seq AS chapter_seq, ch.title AS chapter_title,
                       c.progress_pct, c.text, c.mentioned_entities_json,
                       0.0 AS rank_score
                FROM chunks c
                JOIN books b ON b.id = c.book_id
                JOIN chapters ch ON ch.id = c.chapter_id
                WHERE {where_sql}
                ORDER BY b.era_order ASC, ch.seq ASC, c.chunk_index ASC
                LIMIT ?
            """
            rows = conn.execute(sql, (*params, limit)).fetchall()

        results = []
        for r in rows:
            d = dict(r)
            d["mentioned_entities"] = json.loads(d.pop("mentioned_entities_json"))
            results.append(d)
        return results
    finally:
        conn.close()


def format_entity_card_md(card: dict[str, Any]) -> str:
    lines = [f"### {card['canonical_name']}（{card['entity_type']} | 适用时代：{card['era_scope']}）"]
    if card.get("aliases"):
        lines.append(f"- 别名/称号：{'、'.join(card['aliases'])}")
    if card.get("faction"):
        lines.append(f"- 所属势力：{card['faction']}")
    if card.get("martial_souls"):
        lines.append(f"- 武魂/体系：{' / '.join(card['martial_souls'])}")
    if card.get("power_profile"):
        lines.append(f"- 实力与机制：{card['power_profile']}")
    if card.get("personality_anchor"):
        lines.append(f"- 性格锚点：{card['personality_anchor']}")
    if card.get("description"):
        lines.append(f"- 档案简介：{card['description']}")
    if card.get("stage_snapshots"):
        stages = [f"{s['stage']}（{s['power']}）：{s['status']}" for s in card["stage_snapshots"]]
        lines.append(f"- 阶段状态：{'；'.join(stages)}")
    if card.get("relations"):
        rel_strs = [
            f"{r['src_name']}—[{r['relation_type']}]→{r['dst_name']}（{r['description']}）"
            for r in card["relations"][:6]
        ]
        lines.append(f"- 关键关系：{'；'.join(rel_strs)}")
    if card.get("book_appearances"):
        app_strs = [
            f"{a['book_title']}第{a['first_seq']}章起（出现{a['mentions']}次/{a['chapter_hits']}章）"
            for a in card["book_appearances"][:3]
        ]
        lines.append(f"- 原著出场锚点：{'；'.join(app_strs)}")
    return "\n".join(lines)


def build_llm_lore_context(
    query_text: str,
    era_key: str,
    max_progress_pct: float = 100.0,
    include_secrets: bool = False,
    include_passages: bool = True,
    max_chars: int = 4500,
    db_path: Path | None = None,
) -> str:
    """
    Assemble a compact, anti-spoiler, LLM-optimized Markdown knowledge packet from douluo_lore.db.
    Ideal for direct injection into Narrator / World Simulator prompts.
    """
    sections: list[str] = []

    # 1. Era overview rule
    rules = get_world_rules(era_key=era_key, include_secrets=include_secrets, db_path=db_path)
    era_rules = [r for r in rules if r["layer"] == "era"]
    if era_rules:
        sections.append("## 一、当前时代总纲\n" + "\n\n".join(f"**{r['title']}**\n{r['content']}" for r in era_rules[:2]))

    # 2. Matched entity cards
    cards = match_entities_in_text(
        query_text,
        era_key=era_key,
        max_progress_pct=max_progress_pct,
        include_secrets=include_secrets,
        limit=5,
        db_path=db_path,
    )
    if cards:
        sections.append("## 二、命中核心实体档案\n" + "\n\n".join(format_entity_card_md(c) for c in cards))

    # 3. Relevant timeline events (filtered by actor/title overlap or upcoming progress)
    events = get_timeline_events(era_key=era_key, max_progress_pct=max_progress_pct, include_future=False, limit=15, db_path=db_path)
    matched_events = [
        ev for ev in events
        if any(a in query_text for a in ev["key_actors"]) or any(tok in ev["title"] for tok in re.split(r"\s+", query_text) if len(tok) >= 2)
    ]
    chosen_events = matched_events[:4] if matched_events else events[-3:]
    if chosen_events:
        ev_lines = []
        for ev in chosen_events:
            prereq = "；".join(ev["prerequisites"])
            ev_lines.append(
                f"- **{ev['title']}**（{ev['scheduled_time']} | 进度约 {ev['progress_pct']}%）\n"
                f"  - 前置条件：{prereq}\n"
                f"  - 原著结局：{ev['canon_outcome']}"
            )
        sections.append("## 三、相关原著因果节点（≤当前进度）\n" + "\n".join(ev_lines))

    # 4. Canon novel passages (strictly capped by era_key and max_progress_pct)
    if include_passages:
        passages = search_canon_passages(
            query_text,
            era_key=era_key,
            max_progress_pct=max_progress_pct,
            limit=3,
            db_path=db_path,
        )
        if passages:
            p_lines = []
            for p in passages:
                snippet = p["text"][:450].replace("\n", " ")
                if len(p["text"]) > 450:
                    snippet += "..."
                p_lines.append(
                    f"- **《{p['book_title']}》{p['chapter_title']}（进度 {p['progress_pct']}%）**：{snippet}"
                )
            sections.append("## 四、原著佐证片段（已做时代与防剧透截断）\n" + "\n".join(p_lines))

    result = "\n\n".join(sections)
    if len(result) > max_chars:
        result = result[: max_chars - 20] + "\n\n…（已按 Token 预算截断）"
    return result

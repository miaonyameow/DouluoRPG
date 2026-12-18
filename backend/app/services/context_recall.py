"""Local, budgeted event selection. Never reuse results between saves or roles."""
from __future__ import annotations

import json
import re
import sqlite3
from collections import Counter
from functools import lru_cache

from app.services.events import event_info
from app.services.memory_service import VISIBLE_MEMORY
from app.schemas.world import RecalledMemory
from app.services.worldbook_engine import estimate_tokens


def setting(params: dict, key: str, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(hi, int(params[key])))
    except (KeyError, ValueError, OverflowError, TypeError):
        return default


def recent_turns(rows: list[sqlite3.Row]) -> list[list[dict[str, str]]]:
    """Newest first. A first-turn prologue can have no player message."""
    groups: dict[int, list[dict[str, str]]] = {}
    for r in rows:
        groups.setdefault(r["turn_index"], []).insert(0, {"role": r["role"], "content": r["content"]})
    turns = []
    for number, group in groups.items():
        roles = [m["role"] for m in group]
        if roles != ["user", "assistant"] and not (number == 1 and roles == ["assistant"]):
            break
        turns.append(group)
    return turns


def message_cost(m: dict[str, str]) -> int:
    # Include per-message envelope and rounding.
    return 6 + estimate_tokens(m["content"])


def _terms(text: str) -> set[str]:
    tokens = set()
    for word in re.findall(r"[\u4e00-\u9fff]+|[a-z0-9_]{2,}", text.lower()):
        if word.isascii():
            tokens.add(word)
        else:
            tokens.update(word[i:i+2] for i in range(len(word)-1))
    return tokens


@lru_cache(maxsize=3072)
def _indexed_terms(text: str) -> frozenset[str]:
    return frozenset(_terms(text))


def _note_terms(text: str, single: str = "") -> frozenset[str]:
    # Cache small immutable text features only, never role-dependent matches.
    tokens = _indexed_terms(text) if len(text) <= 768 else frozenset(_terms(text))
    return tokens | {single} if single and single in text else tokens


def memory_sources(row: sqlite3.Row):
    if row["memory_type"] != "LTM" or not row["source_json"] or row["source_json"] == "[]":
        return
    raw = row["source_json"]
    sources = _archive(raw) if len(raw) <= 16384 else _parse_archive(raw)
    for source in sources:
        yield source.copy()


@lru_cache(maxsize=384)
def _archive(raw: str):
    return _parse_archive(raw)


def _parse_archive(raw: str):
    result = []
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return ()
    if isinstance(data, list):
        for source in data:
            if (isinstance(source, dict)
                    and all(isinstance(source.get(k), str) for k in ("location", "event_date", "summary_text"))
                    and all(isinstance(source.get(k), int) for k in ("start_turn", "end_turn"))):
                result.append(source)
    return tuple(result)


def recall(rows: list[sqlite3.Row], *, action: str, scene: str, location: str, tasks: str,
           names: list[str], turn: int, budget: int, permanent: set[str], role: str = "narrator",
           covered: set[int] | None = None, limit: int = 10) -> tuple[str, list[RecalledMemory]]:
    """Rank summary and underlying notes together, sending at most one version per LTM."""
    if budget <= 0:
        return "", []
    query = _terms(action)
    # Only explicit one-character searches opt in. Expanding every Chinese
    # sentence to unigrams would swamp matches on names and phrases.
    single = action.strip() if re.fullmatch(r"[\u4e00-\u9fff]", action.strip()) else ""
    if single:
        query.add(single)
    covered = covered or set()
    scene_terms, task_terms = _terms(scene), _terms(tasks)
    numbers = {int(n) for n in re.findall(r"#\s*(\d{1,9})(?!\d)", action)}
    numbers.update(int(n) for n in re.findall(r"第\s*(\d{1,9})\s*回合", action))
    mentioned = [n for n in names if n and n in action]
    candidates = []
    freq: Counter[str] = Counter()
    for row in rows:
        info = event_info(row)
        fact = row["memory_type"] == "HEM"
        if role == "narrator" and fact and info.always:
            continue
        if role == "clerk" and (fact or not info.pending):
            continue
        if role == "danmaku" and (not fact or info.known_by):
            continue
        if role == "divine" and info.known_by and not {"唐三", "神界"}.intersection(info.known_by):
            continue
        sources = [] if role == "clerk" else list(memory_sources(row))
        for index, note in enumerate([row, *sources]):
            body = note["summary_text"].strip()
            if not body or body in permanent:
                continue
            # Only suppress notes actually present as complete dialogue in this request.
            if (covered and not fact and not info.pending and
                    (index or row["memory_type"] == "STM" or row["source_json"] not in ("", "[]") or info.from_turn)
                    and 0 <= note["end_turn"] - note["start_turn"] < len(covered)
                    and all(n in covered for n in range(note["start_turn"], note["end_turn"]+1))):
                continue
            label = "、".join(info.people)
            status = "未了" if info.pending else "已了（勿重复触发）" if info.resolved else ""
            scope = ("仅知情者：" + "、".join(info.known_by)) if info.known_by else ""
            text = " ".join(filter(None, (note["event_date"], note["location"], info.title, label,
                                          status, body, info.consequence, scope)))
            terms = _note_terms(text, single)
            freq.update(terms & query)
            candidates.append((row, note, index > 0, text, terms, info))

    ranked = []
    for row, note, archived, text, terms, info in candidates:
        start, end = note["start_turn"], note["end_turn"]
        age = max(0, turn - end)
        score = 10 / (1 + age / 7)
        reasons = []
        if any(start <= n <= end for n in numbers):
            score += 150 if archived else 100
            reasons.append("指定回合")
        hits = [n for n in mentioned if n in text]
        if hits:
            score += 20
            reasons.append("人物 " + "、".join(hits[:2]))
        overlap = sorted(query & terms, key=lambda t: (freq[t], t))
        if overlap:
            score += sum((1 if t == single else 3) + 8 / freq[t] for t in overlap[:6])
            reasons.append("行动 " + "、".join(overlap[:3]))
        if location and location in text:
            score += 5
            reasons.append("当前地点")
        if task_terms & terms:
            score += min(8, 2 * len(task_terms & terms))
            reasons.append("进行中任务")
        if len(scene_terms & terms) >= 2:
            score += min(5, len(scene_terms & terms) / 2)
            reasons.append("近期场景")
        if row["memory_type"] == "HEM" and not info.always and role != "critique":
            # A shared timestamp or default location alone is not a match.
            topic_text = " ".join([info.title, note["summary_text"], *info.people])
            topic = _note_terms(topic_text, single)
            if not (topic & (query | task_terms) or len(scene_terms & topic) >= 2
                    or any(start <= n <= end for n in numbers)):
                continue
        if info.important:
            score += 14 if role in ("world", "divine") else 7
            reasons.append("重要事件")
        if info.pending:
            score += 21 if role == "director" else 11
            reasons.append("未了事项")
        if row["memory_type"] == "HEM":
            score += 15 if info.always else 3
            reasons.append("世界事实")
        if age <= 14 or not reasons:
            reasons.append("近期衔接")
        if age > 14 and reasons == ["近期衔接"]:
            continue
        # Prefer the condensed note unless its source has a stronger match.
        if archived:
            score -= 3
            reasons.append("归约前纪要")
        ranked.append((score, end, row["id"], archived, note, row["memory_type"], text, reasons))

    selected = []
    taken = set()
    seen = set()
    header = "【相关前情（回合顺序，过往状态以当前快照和永久事实为准）】"
    remaining = budget - estimate_tokens(header) - 1
    for _, end, mid, archived, note, kind, text, reasons in sorted(ranked, key=lambda item: item[:3], reverse=True):
        key = note["summary_text"].strip()
        if mid in taken or key in seen:
            continue
        start = note["start_turn"]
        span = f"{start}–{end}" if start != end else str(start)
        line = f"- [{kind} #{span}] {text}"
        cost = estimate_tokens(line) + 2
        if cost > remaining:
            continue
        selected.append(RecalledMemory(memory_id=mid, memory_type=kind, start_turn=start, end_turn=end,
                                       from_archive=archived, reasons=reasons, text=line, estimated_tokens=cost))
        taken.add(mid)
        seen.add(key)
        remaining -= cost
        if len(selected) >= limit:
            break
    selected.sort(key=lambda m: (m.start_turn, m.memory_id))
    return ("\n".join([header, *(m.text for m in selected)]) if selected else ""), selected


# (estimated token allowance, row ceiling). The narrator uses its own adjustable budget.
POLICIES = {
    "director": (1600, 10), "world": (1600, 12), "divine": (950, 8),
    "clerk": (550, 6), "critique": (2200, 25), "danmaku": (280, 1),
}


def agent_memories(conn: sqlite3.Connection, save_id: int, role: str, focus: str) -> list[dict]:
    """Use the same ranking for auxiliary agents, with role-specific visibility and inputs."""
    budget, limit = POLICIES[role]
    visible = VISIBLE_MEMORY if role in {"danmaku", "clerk", "critique"} else "1"
    state = conn.execute("SELECT current_turn,current_location,scene_summary FROM saves WHERE id=?",
                         (save_id,)).fetchone()
    if not state:
        return []
    # Avoid loading entire archived chapters to find six unresolved entries or one public fact.
    subset = {
        "clerk": "AND memory_type!='HEM' AND event_json!='{}'",
        "danmaku": "AND memory_type='HEM'",
    }.get(role, "")
    rows = conn.execute(f"""SELECT id,start_turn,end_turn,summary_text,event_date,location,
                                  memory_type,event_json,source_json
                           FROM memory_summaries WHERE save_id=? {subset} AND {visible} ORDER BY id""",
                        (save_id,)).fetchall()
    if not rows:
        return []
    names = [r[0] for r in conn.execute("SELECT name FROM npcs WHERE save_id=? AND known_by_player=1", (save_id,))]
    _, picked = recall(rows, action=focus, scene=state["scene_summary"] or "", location=state["current_location"] or "",
                       tasks="", names=names, turn=state["current_turn"], budget=budget,
                       permanent=set(), role=role, limit=limit)
    by_id = {row["id"]: row for row in rows}
    result = []
    for hit in picked:
        row = by_id[hit.memory_id]
        # Correction targets must be the editable parent, never one of its archived notes.
        if role == "critique":
            result.append({**dict(row), "summary_text": hit.text if hit.from_archive else row["summary_text"]})
        else:
            result.append({"id": row["id"], "memory_type": row["memory_type"], "summary_text": hit.text})
    return result

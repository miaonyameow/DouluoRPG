"""Public story text only. No model logs, hidden notes or snapshots in the index."""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.db import db_session
from app.services.revision import revision

router = APIRouter(prefix="/api/saves/{save_id}/reading", tags=["reading"])
CHAPTER = 20
PAGE = 30


@router.get("")
def search(save_id: int, q: str = Query("", max_length=150), favorites: bool = False,
           chapter: int = Query(0, ge=0, le=1000000), offset: int = Query(0, ge=0, le=10000000)):
    term = q.strip()
    digits = term.removeprefix("#")
    by_turn = digits.isdecimal() and len(digits) <= 9
    filters = ["a.save_id=?", "a.role='assistant'"]
    args = [save_id]
    if favorites:
        filters.append("a.favorite_text<>''")
    if chapter:
        filters.append("a.turn_index BETWEEN ? AND ?")
        args.extend([(chapter-1)*CHAPTER+1, chapter*CHAPTER])
    if by_turn:
        filters.append("a.turn_index=?")
        args.append(int(digits))
    elif term:
        filters.append("(instr(lower(a.content),lower(?)) OR instr(lower(u.content),lower(?)))")
        args.extend([term,term])
    with db_session() as conn:
        conn.execute("BEGIN")
        revision(conn, save_id)
        rows = conn.execute(f"""
            SELECT a.id, a.turn_index, a.content, u.content AS action, a.favorite_text
            FROM messages a LEFT JOIN messages u
              ON a.save_id=u.save_id AND u.turn_index=a.turn_index AND u.role='user'
            WHERE {" AND ".join(filters)}
            ORDER BY a.turn_index DESC LIMIT ? OFFSET ?
        """, (*args, PAGE+1, offset)).fetchall()
        groups = conn.execute("""
            SELECT (turn_index-1)/?+1 AS chapter, MIN(turn_index) AS first, MAX(turn_index) AS last
            FROM messages WHERE save_id=? AND role='assistant' GROUP BY chapter ORDER BY chapter DESC
        """, (CHAPTER, save_id)).fetchall()
    hits = []
    for row in rows[:PAGE]:
        query = "" if by_turn else term.lower()
        candidates = [row["favorite_text"] if favorites else "", row["action"] or "", row["content"]]
        source = next((t for t in candidates if t and query in t.lower()),row["content"])
        index = max(0, source.lower().find(query)-14)
        hits.append(dict(id=row["id"],turn=row["turn_index"],favorite=bool(row["favorite_text"]),
                         excerpt=("…" if index else "") + source[index:index+90].strip()))
    return dict(items=hits, chapters=[dict(g) for g in groups], more=len(rows)>PAGE)


@router.get("/{turn}")
def read_turn(save_id: int, turn: int):
    with db_session() as conn:
        messages = conn.execute("""
            SELECT role, id, content, favorite_text FROM messages
            WHERE save_id=? AND turn_index=? ORDER BY id
        """, (save_id, turn)).fetchall()
    assistant = next((r for r in messages if r["role"]=="assistant"), None)
    if not assistant:
        raise HTTPException(404, "未找到这一回合")
    return dict(id=assistant["id"],turn=turn,content=assistant["content"],favorite_text=assistant["favorite_text"],
                action=next((r["content"] for r in messages if r["role"]=="user"), ""))


class Favorite(BaseModel):
    text: str = Field(max_length=1000)


@router.put("/{message_id}/favorite")
def save_favorite(save_id: int, message_id: int, payload: Favorite):
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT content FROM messages WHERE save_id=? AND id=? AND role='assistant'",
                           (save_id, message_id)).fetchone()
        if not row:
            raise HTTPException(404, "该正文已不存在")
        if payload.text not in row["content"]:
            raise HTTPException(409, "摘录与原文不符，请重新选取")
        conn.execute("UPDATE messages SET favorite_text=? WHERE save_id=? AND id=?",
                     (payload.text,save_id,message_id))
    return {"favorite_text": payload.text}

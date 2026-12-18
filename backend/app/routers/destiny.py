"""Independent, durable branch points. Only explicit actions create or delete anchors."""
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from app.db import db_session
from app.services.revision import begin_checked
from app.services.save_archive import export_save, import_save
from app.services.settlement import is_settling

router = APIRouter(prefix="/api/destiny", tags=["destiny"])


class Anchor(BaseModel):
    title: str = Field(max_length=60)
    note: str = Field(default="", max_length=300)
    turn: int = Field(ge=0, le=10000000)
    revision: int = Field(ge=0)


class Branch(BaseModel):
    name: str = Field(max_length=80)
    note: str = Field(default="", max_length=300)
    cover: Literal["竹", "月", "雪", "焰"] = "竹"


@router.get("")
def tree():
    with db_session() as conn:
        conn.execute("BEGIN")
        paths = conn.execute("""
            SELECT s.id,s.name,s.current_turn,s.current_location,s.current_date,s.revision,
                   c.name AS hero,c.gold_coins,b.anchor_id,b.cover,b.note,
                   (SELECT count(*) FROM npcs n WHERE n.save_id=s.id AND n.known_by_player=1) AS known
              FROM saves s LEFT JOIN characters c ON c.save_id=s.id
              LEFT JOIN story_branches b ON b.save_id=s.id ORDER BY s.id
        """).fetchall()
        anchors = conn.execute("""
            SELECT id,source_id,source_name,turn,title,note,created_at,length(archive) AS bytes
            FROM story_anchors ORDER BY turn,id
        """).fetchall()
        result = []
        for path in paths:
            turns = [r[0] for r in conn.execute("""
                SELECT turn_index FROM messages WHERE save_id=? AND role='assistant'
                AND state_status='done' AND length(state_snapshot_json)>4
                AND turn_index<? ORDER BY turn_index DESC LIMIT 14
            """, (path["id"], path["current_turn"]))]
            from app.services.chronicle import portrait
            from app.services.living import load
            summary=portrait(load(conn,path["id"]))
            summary["fates"]={x["name"]:x["life_status"]+" · "+x["power_desc"]+" · "+x["relationship"] for x in conn.execute("SELECT * FROM npcs WHERE save_id=? AND known_by_player=1",(path["id"],))}
            result.append({**dict(path),**summary, "turns": [path["current_turn"], *turns]})
        return {"paths": result, "anchors": [dict(a) for a in anchors]}


@router.post("/saves/{sid}/anchors", status_code=201)
def create_anchor(sid: int, payload: Anchor):
    if not payload.title.strip():
        raise HTTPException(422, "请填写锚点名称")
    if is_settling(sid):
        raise HTTPException(409, "请等待结算完成")
    raw = export_save(sid, turn=payload.turn, expected=payload.revision)
    with db_session() as conn:
        begin_checked(conn, sid, payload.revision)
        key = conn.execute("""
            INSERT INTO story_anchors(source_id,source_name,turn,title,note,archive)
            SELECT id,name,?,?,?,? FROM saves WHERE id=?
        """, (payload.turn, payload.title.strip(), payload.note.strip(), raw, sid)).lastrowid
        return {"id": key}


def archive(aid: int) -> bytes:
    with db_session() as conn:
        row = conn.execute("SELECT archive FROM story_anchors WHERE id=?", (aid,)).fetchone()
        if not row:
            raise HTTPException(404, "锚点不存在")
        return row[0]


@router.get("/anchors/{aid}/export")
def download(aid: int):
    return Response(archive(aid), media_type="application/json", headers={
        "Content-Disposition": f'attachment; filename="anchor-{aid}.json"',
        "Cache-Control": "no-store",
    })


@router.post("/anchors/{aid}/fork", status_code=201)
def fork(aid: int, payload: Branch):
    if not payload.name.strip():
        raise HTTPException(422, "请填写世界线名称")
    return import_save(archive(aid), branch=(aid, payload.name.strip(), payload.cover, payload.note.strip()))


@router.delete("/anchors/{aid}", status_code=204)
def remove_anchor(aid: int):
    with db_session() as conn:
        if not conn.execute("DELETE FROM story_anchors WHERE id=?", (aid,)).rowcount:
            raise HTTPException(404, "锚点不存在")

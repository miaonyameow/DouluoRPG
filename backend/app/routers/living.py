from fastapi import APIRouter, HTTPException
from app.db import db_session
from app.services import living
from app.services.save_state import load_save_full_state
from app.services.revision import begin_checked, revision

router = APIRouter(prefix="/api/saves/{sid}/living", tags=["living"])


def read(conn, sid):
    rev = revision(conn, sid)
    data = living.load(conn, sid)
    return dict(revision=rev, **living.view(conn, sid, data, load_save_full_state(conn, sid)))


@router.get("")
def show(sid: int):
    with db_session() as conn:
        conn.execute("BEGIN")
        return read(conn, sid)


@router.post("")
def change(sid: int, expected: int, body: dict):
    with db_session() as conn:
        begin_checked(conn, sid, expected)
        if conn.execute(
            "SELECT 1 FROM messages WHERE save_id=? AND state_status!='done'", (sid,)
        ).fetchone():
            raise HTTPException(409, "请先完成结算")
        data = living.load(conn, sid)
        op = body.get("op")
        if op == "settings":
            from app.services.lives import OPTIONS

            values = body.get("settings")
            if (
                not isinstance(values, dict)
                or set(values) != set(OPTIONS)
                or not all(type(x) is bool for x in values.values())
            ):
                raise HTTPException(422, "世界规则不完整")
            data["settings"] = values
        elif op in ("promise", "send", "honor"):
            from app.services.correspondence import command

            command(conn, sid, data, body)
        elif op == "stance":
            from app.services.correspondence import contact, read_mind, persist
            from app.services.lives import options

            row = contact(conn, sid, str(body.get("name", "")))
            if (
                not options(data)["多维关系"]
                or not row
                or body.get("value") not in ["信赖", "观望", "疏远"]
            ):
                raise HTTPException(409, "无法更改关系")
            m = read_mind(row)
            m.life["stance"] = body["value"]
            persist(conn, row, m)
        elif op == "keep":
            saved = data.setdefault("saved", [])
            old = next((x for x in saved if x["id"] == body.get("id")), None)
            item = next((x for x in data["log"] if x["id"] == body.get("id")), None)
            if old:
                saved.remove(old)
            elif item and len(saved) < 80:
                saved.append(item)
            else:
                raise HTTPException(409, "信件已失效或收藏已满")
        elif op == "pulse":
            if body.get("interval") not in [4, 8, 16]:
                raise HTTPException(422, "无效的推演频率")
            data["pulse"] = int(body["interval"])
        elif op == "cancel":
            data.pop("resume", None)
        else:
            raise HTTPException(422, "未知操作")
        living.save(conn, sid, data)
        return read(conn, sid)

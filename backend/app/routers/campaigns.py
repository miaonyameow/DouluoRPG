"""Local bookshelf tools. Requests never accept filesystem paths."""
import json

from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from app.db import db_session
from app.schemas.game import SaveResponse
from app.services.save_archive import MAX_BYTES, export_save, import_save
from app.services.settlement_jobs import pending
from app.services.settlement import resume_followup

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])


@router.get("/{save_id}/export")
def download(save_id: int):
    return Response(export_save(save_id), media_type="application/json", headers={
        "Content-Disposition": f'attachment; filename="douluo-{save_id}.json"',
        "Cache-Control": "no-store",
    })


@router.post("/import", status_code=201, response_model=SaveResponse)
async def upload(request: Request):
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "备份文件不能超过 64 MiB")
        raw.extend(chunk)
    return await run_in_threadpool(import_save, bytes(raw))


@router.get("/pending")
def recoverable():
    with db_session() as conn:
        tasks = []
        for row in conn.execute("SELECT save_id FROM settlement_jobs"):
            job = pending(conn, row[0])
            if job:
                tasks.append(dict(save_id=row[0], message_id=job["message_id"], turn=job["turn_index"],
                                  stage=json.loads(job["stages"])[0]["kind"]))
        return tasks


@router.post("/{save_id}/resume/{message_id}")
async def resume(save_id: int, message_id: int):
    return {"warnings": await resume_followup(save_id, message_id)}

@router.post("/{save_id}/core-copy", status_code=201,response_model=SaveResponse)
def core_copy(save_id:int):
    from app.services.save_archive import dump, SNAPSHOTS
    import hashlib
    envelope=json.loads(export_save(save_id))
    data=envelope["data"]
    data["save"]["enabled_mods_json"]="[]"
    data["save"]["name"]=data["save"]["name"][:42]+" · 本体副本"
    data["characters"][0]["mod_states_json"]="{}"
    # Old rollback images could silently bring back the missing plugins.
    for message in data["messages"]:
        for key in SNAPSHOTS:message[key]="{}"
    envelope["sha256"]=hashlib.sha256(dump(data)).hexdigest()
    return import_save(dump(envelope))

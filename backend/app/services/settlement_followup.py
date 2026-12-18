"""Post-commit compaction, world simulation and final snapshot refresh."""
from __future__ import annotations

import json
import logging
from fastapi import HTTPException

from app.db import db_session
from app.services import settlement_jobs as jobs
from app.services.save_state import build_full_state_snapshot, load_save_full_state
from app.schemas.game import SaveFullStateResponse
from app.schemas.director import WorldTickRequest
from app.services.memory_service import STM_COMPACT_THRESHOLD, compact_stm_to_ltm
from app.services.world_simulator import run_world_pulse, run_world_tick
from app.schemas.character import StateClerkOutput
from app.services.turn_history import check_head


logger = logging.getLogger(__name__)


def schedule(conn, sid: int, mid: int, turn: int, action: str, clerk: StateClerkOutput,
             stm_count: int, boundary: bool, days: int = 0) -> None:
    cutoff = 12 if clerk.event.get("boundary") == "continue" or boundary else STM_COMPACT_THRESHOLD
    stages = []
    if stm_count and (boundary or stm_count >= cutoff):
        stages.append(dict(kind="compact", force=boundary, limit=cutoff))
    from app.services.lives import options
    from app.services.living import load
    life=load(conn,sid)
    pulse=options(life)["世界脉冲"]
    interval=life.get("pulse",4)
    if clerk.major_intervention_flag:
        stages.append(dict(kind="tick", activity=clerk.stm_summary[:300] or "重大剧情干预",
                           note=(clerk.stm_summary or action)[:500]))
    elif pulse and (days >= interval*7//4 or (turn >= 2 and turn % interval == 0)):
        stages.append(dict(kind="pulse"))
    if stages:
        stages.append(dict(kind="snapshot"))
    jobs.enqueue(conn, sid, mid, stages)


async def after_commit(
    save_id: int, msg_id: int, latest_state: SaveFullStateResponse, warnings: list[str],
) -> tuple[SaveFullStateResponse, bool]:
    compacted = False
    with db_session() as conn:
        job = jobs.pending(conn, save_id)
        if not job or job["message_id"] != msg_id:
            return latest_state, False
        stages = json.loads(job["stages"])

    for step in stages:
        kind = step["kind"]
        try:
            if kind == "compact":
                result = await compact_stm_to_ltm(save_id, force=step["force"], limit=step["limit"],
                                                  allow_fallback=True, job_id=msg_id)
                compacted = result.compacted
                if not compacted:  # A no-op never entered the compaction write transaction.
                    with db_session() as conn:
                        conn.execute("BEGIN IMMEDIATE")
                        jobs.guard(conn, save_id, msg_id, kind)
                        jobs.advance(conn, save_id, msg_id, kind)
            elif kind == "tick":
                tick = await run_world_tick(save_id, WorldTickRequest(
                    advance_days=0, activity_desc=step["activity"], major_event_note=step["note"],
                    trigger_reason="major_intervention"), job_id=msg_id)
                if tick.new_butterflies or tick.updated_events:
                    warnings.append("重大干预已触发活世界蝴蝶效应推演，世界线与未来预告已更新！")
            elif kind == "pulse":
                pulse = await run_world_pulse(save_id, reason=f"turn_{job['turn_index']}", job_id=msg_id)
                if pulse.new_rumors_count:
                    warnings.append(f"📰 《斗罗风闻报》已更新 {pulse.new_rumors_count} 条新风闻。")
            elif kind == "snapshot":
                with db_session() as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    check_head(conn, save_id, msg_id)
                    jobs.guard(conn, save_id, msg_id, kind)
                    latest_state = load_save_full_state(conn, save_id)
                    refreshed = json.dumps(build_full_state_snapshot(conn, save_id), ensure_ascii=False)
                    conn.execute("UPDATE messages SET state_snapshot_json=? WHERE id=?", (refreshed, msg_id))
                    jobs.advance(conn, save_id, msg_id, kind)
        except HTTPException:
            raise
        except Exception:
            logger.exception("Follow-up failed save=%s stage=%s", save_id, kind)
            warnings.append("回合已结算，后续任务未完成。请在推进剧情前打开冒险书架补办。")
            with db_session() as conn:
                latest_state = load_save_full_state(conn, save_id)
            break
    return latest_state, compacted

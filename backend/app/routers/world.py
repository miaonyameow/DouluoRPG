from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Query

from app.services import npc_mind
from app.services.revision import begin_checked, revision
from app.db import db_session
from app.schemas.director import (
    ButterflyLogItem,
    DirectorStateResponse,
    DirectorUpdateRequest,
    DivineWatchLogItem,
    DivineWatchState,
    UpcomingForecastItem,
    WorldTickRequest,
    WorldTickResponse,
)
from app.schemas.game import WorldPulseResponse
from app.services.director_service import regenerate_director_outline
from app.services.divine_watch_service import (
    _tier_from_score,
    consolidate_divine_watch_logs,
    evaluate_divine_watch,
    load_divine_watch_state,
)
from app.services.world_simulator import (
    _row_to_butterfly,
    _row_to_forecast,
    load_director_state,
    run_world_pulse,
    run_world_tick,
)

router = APIRouter(prefix="/api/saves", tags=["world_director"])


def _apply_fog_of_war(state: DirectorStateResponse, gm_view: bool = False) -> DirectorStateResponse:
    """
    When fog_of_war is enabled (and not in GM debug view):
      - Mask unrevealed `upcoming_forecasts.spoiler_detail` until player explicitly clicks to reveal.
      - Mask `butterfly_logs.world_truth` for entries with `known_by_player == False` (rumor stays visible).
      - Filter unknown faction dynamics.
    """
    if not state.fog_of_war or gm_view:
        return state

    masked_forecasts = [
        fc.model_copy(update={"spoiler_detail": ""}) if not fc.revealed else fc
        for fc in state.upcoming_forecasts
    ]
    masked_butterflies = [
        bf.model_copy(
            update={
                "cause": "诱因尚未查明",
                "rumor_text": "" if bf.rumor_in_transit else bf.rumor_text,
                "world_truth": "【战争迷雾遮蔽】该世界真相尚未被主角获知（可于剧情中打听或点击手动揭晓）。"
            }
        )
        if not bf.known_by_player
        else bf
        for bf in state.butterfly_logs
    ]
    visible_factions = [fd for fd in state.faction_dynamics if fd.known_by_player]

    masked_dw = state.divine_watch
    if masked_dw is not None:
        masked_logs = [
            lg.model_copy(
                update={
                    "tang_san_thought": "【战争迷雾遮蔽】天穹云端之上似乎有某种审视掠过（点击手动揭晓神界密录）。",
                    "intervention_action": "【战争迷雾遮蔽】神界暗子动向尚未被主角洞悉。",
                }
            )
            if not lg.revealed
            else lg
            for lg in masked_dw.logs
        ]
        masked_dw = masked_dw.model_copy(
            update={
                "narrator_directive": "",
                "active_agents": ["【战争迷雾遮蔽】"] if masked_dw.active_agents else [],
                "logs": masked_logs,
            }
        )

    return state.model_copy(
        update={
            "upcoming_forecasts": masked_forecasts,
            "butterfly_logs": masked_butterflies,
            "faction_dynamics": visible_factions,
            "divine_watch": masked_dw,
        }
    )


@router.get("/{save_id}/director", response_model=DirectorStateResponse)
def get_director_state(
    save_id: int,
    gm_view: bool = Query(default=False, description="GM 调试视角：忽略战争迷雾返回完整真相"),
) -> DirectorStateResponse:
    with db_session() as conn:
        try:
            state = load_director_state(conn, save_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _apply_fog_of_war(state, gm_view=gm_view)


@router.put("/{save_id}/director", response_model=DirectorStateResponse)
async def update_director_state(
    save_id: int,
    payload: DirectorUpdateRequest,
) -> DirectorStateResponse:
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            current = load_director_state(conn, save_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        new_int = payload.director_intensity or current.director_intensity
        # Update save-level director_intensity / fog_of_war / divine_watch_enabled if provided
        if (
            payload.director_intensity is not None
            or payload.fog_of_war is not None
            or payload.divine_watch_enabled is not None
        ):
            new_fog = (
                (1 if payload.fog_of_war else 0)
                if payload.fog_of_war is not None
                else (1 if current.fog_of_war else 0)
            )
            cur_dw_en = 1 if (current.divine_watch is None or current.divine_watch.enabled) else 0
            new_dw_en = (
                (1 if payload.divine_watch_enabled else 0)
                if payload.divine_watch_enabled is not None
                else cur_dw_en
            )
            conn.execute(
                """
                UPDATE saves
                SET director_intensity = ?, fog_of_war = ?, divine_watch_enabled = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (new_int, new_fog, new_dw_en, save_id),
            )

        # Update editable outline fields
        new_goal = payload.player_goal if payload.player_goal is not None else current.outline.player_goal
        new_title = (
            payload.current_arc_title
            if payload.current_arc_title is not None
            else current.outline.current_arc_title
        )
        new_beats_json = (
            json.dumps([b.model_dump() for b in payload.arc_beats], ensure_ascii=False)
            if payload.arc_beats is not None
            else json.dumps([b.model_dump() for b in current.outline.arc_beats], ensure_ascii=False)
        )
        new_threads_json = (
            json.dumps(payload.long_term_threads, ensure_ascii=False)
            if payload.long_term_threads is not None
            else json.dumps(current.outline.long_term_threads, ensure_ascii=False)
        )
        new_cue = current.outline.last_director_cue
        if payload.last_director_cue is not None:
            new_cue = payload.last_director_cue
        if new_int == "sandbox":
            new_cue = ""

        conn.execute(
            """
            UPDATE director_outlines
            SET player_goal = ?, current_arc_title = ?, arc_beats_json = ?,
                long_term_threads_json = ?, last_director_cue = ?,
                stagnation_counter = CASE WHEN ? THEN 0 ELSE stagnation_counter END,
                updated_at = CURRENT_TIMESTAMP
            WHERE save_id = ?
            """,
            (new_goal, new_title, new_beats_json, new_threads_json, new_cue, new_int == "sandbox", save_id),
        )
        updated = load_director_state(conn, save_id)

    if payload.regenerate_outline:
        updated = await regenerate_director_outline(save_id, new_goal)

    return _apply_fog_of_war(updated, gm_view=False)


@router.post("/{save_id}/world-tick", response_model=WorldTickResponse)
async def trigger_world_tick(
    save_id: int,
    payload: WorldTickRequest | None = None,
) -> WorldTickResponse:
    req = payload or WorldTickRequest()
    try:
        res = await run_world_tick(save_id, req)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    state = _apply_fog_of_war(res.state)
    if not state.fog_of_war:
        return res
    private = (any(not b.known_by_player for b in res.new_butterflies)
               or any(not f.known_by_player for f in res.faction_dynamics))
    return res.model_copy(update={
        "state": state,
        "summary": f"时间推进至 {res.new_date}，{len(res.updated_events)} 个事件有进展。" if private else res.summary,
        "director_cue": "",
        "npc_movements": [] if private else res.npc_movements,
        "new_butterflies": [b for b in state.butterfly_logs if b.id in {x.id for x in res.new_butterflies}],
        "new_forecasts": [f for f in state.upcoming_forecasts if f.id in {x.id for x in res.new_forecasts}],
        "faction_dynamics": state.faction_dynamics,
    })


@router.post("/{save_id}/world-pulse", response_model=WorldPulseResponse)
async def trigger_world_pulse(save_id: int) -> WorldPulseResponse:
    """Refresh watched NPCs' live whereabouts and publish a fresh issue of 《斗罗风闻报》."""
    try:
        return await run_world_pulse(save_id, reason="manual")
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{save_id}/forecasts/{forecast_id}/reveal", response_model=UpcomingForecastItem)
def reveal_forecast(save_id: int, forecast_id: int) -> UpcomingForecastItem:
    """Unlock a single pixel-mosaic spoiler-guarded future event forecast."""
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM upcoming_forecasts WHERE id = ? AND save_id = ?",
            (forecast_id, save_id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="未来事件预告不存在")
        conn.execute(
            "UPDATE upcoming_forecasts SET revealed = 1 WHERE id = ?",
            (forecast_id,),
        )
        updated = conn.execute("SELECT * FROM upcoming_forecasts WHERE id = ?", (forecast_id,)).fetchone()
    return _row_to_forecast(updated)


@router.post("/{save_id}/butterflies/{butterfly_id}/reveal", response_model=ButterflyLogItem)
def reveal_butterfly(save_id: int, butterfly_id: int) -> ButterflyLogItem:
    """Mark a butterfly world-truth entry as discovered/revealed by the player."""
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM butterfly_logs WHERE id = ? AND save_id = ?",
            (butterfly_id, save_id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="蝴蝶效应记录不存在")
        conn.execute(
            "UPDATE butterfly_logs SET known_by_player = 1 WHERE id = ?",
            (butterfly_id,),
        )
        updated = conn.execute("SELECT * FROM butterfly_logs WHERE id = ?", (butterfly_id,)).fetchone()
    return _row_to_butterfly(updated)


@router.post("/{save_id}/divine-watch/check", response_model=DirectorStateResponse)
async def trigger_divine_watch_check(save_id: int) -> DirectorStateResponse:
    """Manually trigger Tang San's God Realm surveillance evaluation (Douluo 2)."""
    with db_session() as conn:
        try:
            cur = load_director_state(conn, save_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    if cur.era != "douluo_2":
        raise HTTPException(status_code=400, detail="唐三神界监视仅适用于斗罗二《绝世唐门》时代")
    await evaluate_divine_watch(save_id, trigger_reason="manual", recent_summary="主动检视神界注视动向")
    with db_session() as conn:
        refreshed = load_director_state(conn, save_id)
    return _apply_fog_of_war(refreshed, gm_view=False)


@router.post("/{save_id}/divine-watch/consolidate", response_model=DirectorStateResponse)
async def trigger_divine_watch_consolidate(save_id: int) -> DirectorStateResponse:
    """Manually consolidate repetitive Divine Watch observation logs into a concise digest."""
    with db_session() as conn:
        try:
            cur = load_director_state(conn, save_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
    if cur.era != "douluo_2":
        raise HTTPException(status_code=400, detail="唐三神界监视仅适用于斗罗二《绝世唐门》时代")
    await consolidate_divine_watch_logs(save_id, force=True)
    with db_session() as conn:
        refreshed = load_director_state(conn, save_id)
    return _apply_fog_of_war(refreshed, gm_view=False)


@router.post("/{save_id}/divine-watch/logs/{log_id}/reveal", response_model=DirectorStateResponse)
def reveal_divine_watch_log(save_id: int, log_id: str) -> DirectorStateResponse:
    """Unlock a single fog-of-war masked Divine Watch observation entry."""
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        save_row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
        if save_row is None:
            raise HTTPException(status_code=404, detail="存档不存在")
        dw = load_divine_watch_state(conn, save_row)
        if dw is None:
            raise HTTPException(status_code=400, detail="当前存档未启用神界监视")
        found = False
        updated_logs: list[DivineWatchLogItem] = []
        for lg in dw.logs:
            if lg.id == log_id:
                updated_logs.append(lg.model_copy(update={"revealed": True}))
                found = True
            else:
                updated_logs.append(lg)
        if not found:
            raise HTTPException(status_code=404, detail="未找到对应神界监视记录")
        next_dw = dw.model_copy(update={"logs": updated_logs})
        conn.execute(
            "UPDATE saves SET divine_watch_json = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (next_dw.model_dump_json(), save_id),
        )
        refreshed = load_director_state(conn, save_id)
    return _apply_fog_of_war(refreshed, gm_view=False)


@router.delete("/{save_id}/divine-watch/logs/{log_id}", response_model=DirectorStateResponse)
def delete_divine_watch_log(save_id: int, log_id: str) -> DirectorStateResponse:
    """Manually delete a single Divine Watch observation log and revert its deviation delta."""
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        save_row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
        if save_row is None:
            raise HTTPException(status_code=404, detail="存档不存在")
        dw = load_divine_watch_state(conn, save_row)
        if dw is None:
            raise HTTPException(status_code=400, detail="当前存档未启用神界监视")
        target = next((lg for lg in dw.logs if lg.id == log_id), None)
        if target is None:
            raise HTTPException(status_code=404, detail="未找到对应神界监视记录")
        remaining = [lg for lg in dw.logs if lg.id != log_id]
        next_score = max(0, min(100, dw.deviation_score - target.deviation_delta)) if remaining else 8
        next_tier, next_label = _tier_from_score(next_score)
        next_dw = dw.model_copy(
            update={
                "deviation_score": next_score,
                "tier": next_tier,
                "tier_label": next_label,
                "last_check_turn": remaining[0].turn if remaining else 0,
                "last_check_date": remaining[0].date if remaining else "",
                "narrator_directive": remaining[0].intervention_action if remaining else "",
                "logs": remaining,
            }
        )
        conn.execute(
            "UPDATE saves SET divine_watch_json = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (next_dw.model_dump_json(), save_id),
        )
        refreshed = load_director_state(conn, save_id)
    return _apply_fog_of_war(refreshed, gm_view=False)


@router.get("/{save_id}/npcs/{npc_id}/mind", response_model=npc_mind.MindView)
def inspect_mind(save_id: int, npc_id: int) -> npc_mind.MindView:
    """Explicit GM inspection. Ordinary save responses exclude private knowledge."""
    with db_session() as conn:
        conn.execute("BEGIN")
        rev = revision(conn, save_id)
        row = conn.execute("SELECT * FROM npcs WHERE save_id=? AND id=? AND known_by_player=1",
                           (save_id, npc_id)).fetchone()
        if not row:
            raise HTTPException(404, "未找到已结识角色")
        return npc_mind.MindView(**npc_mind.read_mind(row).model_dump(), revision=rev)


@router.put("/{save_id}/npcs/{npc_id}/mind", response_model=npc_mind.MindView)
def edit_mind(save_id: int, npc_id: int, edit: npc_mind.MindEdit) -> npc_mind.MindView:
    with db_session() as conn:
        begin_checked(conn, save_id, edit.revision)
        row = conn.execute("SELECT * FROM npcs WHERE save_id=? AND id=? AND known_by_player=1",
                           (save_id, npc_id)).fetchone()
        if not row:
            raise HTTPException(404, "未找到已结识角色")
        save = conn.execute("SELECT * FROM saves WHERE id=?", (save_id,)).fetchone()
        mind = npc_mind.read_mind(row)
        if edit.forget is not None:
            if edit.forget >= len(mind.knowledge):
                raise HTTPException(409, "认知记录已变化，请重新打开")
            mind.knowledge.pop(edit.forget)
        elif edit.fact.strip():
            mind.remember(npc_mind.Insight(kind=edit.kind, fact=edit.fact.strip(), source="GM 修订",
                                          turn=save["current_turn"], date=save["current_date"]), manual=True)
        if any(not step.activity.strip() for step in edit.steps):
            raise HTTPException(422, "日程内容不能为空")
        if edit.steps != mind.steps or edit.goal.strip() != mind.goal:
            mind.goal, mind.steps, mind.elapsed = edit.goal.strip(), edit.steps, 0
        npc_mind.persist(conn, row, mind)
        return npc_mind.MindView(**mind.model_dump(), revision=revision(conn, save_id))

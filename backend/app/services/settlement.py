"""Read a consistent turn, call the clerk outside the transaction, then commit and run follow-ups."""
from __future__ import annotations

import json
import logging
from asyncio import to_thread

from dataclasses import dataclass

from fastapi import HTTPException

from app.db import db_session
from app.services import checks, dice, fortune, growth
from app.services.save_archive import automatic_backup
from app.services.save_state import build_full_state_snapshot, load_save_full_state, persist_character
from app.schemas.character import CharacterCreatePayload, StateClerkOutput
from app.schemas.game import SaveFullStateResponse, TurnSettleRequest, TurnSettleResponse
from app.services.context_recall import agent_memories
from app.services.events import record_event, resolve_pending
from app.services.snapshot_service import prune_old_turn_snapshots
from app.services.revision import revision, begin_checked
from app.services.state_validator import apply_state_patch
from app.services.turn_pipeline import run_state_clerk
from app.services.turn_history import check_head
from app.services.turn_journal import journal
from app.services.settlement_npcs import update_npcs
from app.services.settlement_rules import turn_choices, update_scene, update_pacing
from app.services.settlement_followup import after_commit, schedule
from app.services.settlement_jobs import pending


# The local server runs one event loop. Avoid redundant model calls here.
# Persisted revision checks also protect across processes and server restarts.
_settling: set[int] = set()


def is_settling(save_id: int) -> bool:
    return save_id in _settling


async def settle_turn(save_id: int, payload: TurnSettleRequest | None = None) -> TurnSettleResponse:
    if save_id in _settling:
        raise HTTPException(409, "该存档正在结算，请勿重复提交")
    _settling.add(save_id)
    try:
        return await _settle(save_id, payload)
    finally:
        _settling.discard(save_id)


@dataclass(frozen=True)
class PendingTurn:
    expected: int
    state: SaveFullStateResponse
    user_action: str
    narrative_text: str
    msg_id: int
    turn_index: int
    threads: list[dict]
    result: dict


def read_turn(save_id: int, target_msg_id: int | None) -> PendingTurn | TurnSettleResponse:
    """An already settled message returns its choices without invoking the clerk again."""
    with db_session() as conn:
        conn.execute("BEGIN")
        expected = revision(conn, save_id)
        full_state = load_save_full_state(conn, save_id)
        if target_msg_id is not None:
            asst_row = conn.execute(
                "SELECT * FROM messages WHERE id = ? AND save_id = ? AND role = 'assistant'",
                (target_msg_id, save_id),
            ).fetchone()
        else:
            asst_row = conn.execute(
                """
                SELECT * FROM messages
                WHERE save_id = ? AND role = 'assistant'
                ORDER BY id DESC LIMIT 1
                """,
                (save_id,),
            ).fetchone()

        if asst_row is None:
            raise HTTPException(status_code=404, detail="未找到可结算的 AI 回复消息")

        if asst_row["state_status"] == "done":
            try:
                choices = json.loads(asst_row["choices_json"])
            except (ValueError, TypeError):
                choices = []
            return TurnSettleResponse(
                message_id=asst_row["id"], state_status="done",
                journal=json.loads(asst_row["journal_json"]),
                choices=[str(c) for c in choices] if isinstance(choices, list) else [],
                save=full_state.save, character=full_state.character, npcs=full_state.npcs,
            )
        check_head(conn, save_id, asst_row["id"])
        user_row = conn.execute(
            """
            SELECT content FROM messages
            WHERE save_id = ? AND turn_index = ? AND role = 'user'
            ORDER BY id DESC LIMIT 1
            """,
            (save_id, asst_row["turn_index"]),
        ).fetchone()
        user_action = user_row["content"] if user_row else ""
        narrative_text = asst_row["content"]
        msg_id = int(asst_row["id"])
        turn_index = int(asst_row["turn_index"])
        threads = agent_memories(conn, save_id, "clerk", user_action + " " + narrative_text[:600])
    return PendingTurn(expected, full_state, user_action, narrative_text, msg_id, turn_index, threads, json.loads(asst_row["check_json"]))


def commit_turn(
    save_id: int, turn: PendingTurn, clerk_out: StateClerkOutput, updated_char: CharacterCreatePayload,
    choices: list[str], warnings: list[str],
) -> SaveFullStateResponse:
    """Commit all player-visible changes and their rollback snapshot atomically."""
    msg_id, turn_index = turn.msg_id, turn.turn_index
    save = turn.state.save
    with db_session() as conn:
        begin_checked(conn, save_id, turn.expected)
        persist_character(conn, save_id, updated_char)
        from app.services import living
        living.commit(conn, save_id, turn, clerk_out,updated_char)
        update_scene(conn, save_id, save, clerk_out, warnings)
        effective_date, effective_loc = update_npcs(
            conn, save_id, save, clerk_out, turn_index, turn.narrative_text,
        )
        resolve_pending(conn, save_id, clerk_out.event.get("resolved_ids"), {m["id"] for m in turn.threads})
        boundary = record_event(conn, save_id, turn_index, clerk_out, effective_date, effective_loc,
                                save.current_location)
        update_pacing(conn, save_id, turn_index, save, clerk_out, warnings)

        # Capture post-settlement state snapshot for lossless SL rollback to this turn
        latest_state = load_save_full_state(conn, save_id)
        post_snapshot_json = json.dumps(build_full_state_snapshot(conn, save_id), ensure_ascii=False)

        conn.execute(
            """
            UPDATE messages
            SET plans_json = ?, choices_json = ?, journal_json = ?, state_status = 'done', state_snapshot_json = ?
            WHERE id = ?
            """,
            (json.dumps(checks.plans(clerk_out, choices),ensure_ascii=False),
             json.dumps(choices, ensure_ascii=False),
             json.dumps(dice.public(turn.result) + journal(turn.state, latest_state), ensure_ascii=False),
             post_snapshot_json, msg_id),
        )
        prune_old_turn_snapshots(conn, save_id, turn_index)

        stm_count = conn.execute(
            "SELECT COUNT(*) FROM memory_summaries WHERE save_id = ? AND memory_type = 'STM'",
            (save_id,),
        ).fetchone()[0]
        from app.services.world_clock import ordinal
        days = (ordinal(effective_date,save.era) or 0)-(ordinal(save.current_date,save.era) or 0)
        schedule(conn, save_id, msg_id, turn_index, turn.user_action, clerk_out, stm_count, boundary, days)
    return latest_state


async def _settle(save_id: int, payload: TurnSettleRequest | None) -> TurnSettleResponse:
    turn = read_turn(save_id, payload.message_id if payload else None)
    if isinstance(turn, TurnSettleResponse):
        return turn

    full_state, msg_id, turn_index = turn.state, turn.msg_id, turn.turn_index
    user_action, narrative_text = turn.user_action, turn.narrative_text
    char_payload = CharacterCreatePayload.model_validate(
        full_state.character.model_dump(exclude={"id", "save_id"})
    )
    from app.services import living
    with db_session() as conn:
        outgoing=[dict(id=x["id"],name=x["name"],text=x["text"]) for x in living.load(conn,save_id)["queue"] if x["kind"]=="寄信"][:3]
    save_snapshot = {
        "待复信":outgoing,
        "程序裁定": turn.result,
        "未了事项": turn.threads,
        "current_date": full_state.save.current_date,
        "time_of_day": full_state.save.time_of_day,
        "season": full_state.save.season,
        "weather": full_state.save.weather,
        "current_location": full_state.save.current_location,
        "scene_summary": full_state.save.scene_summary,
    }

    try:
        clerk_out = await run_state_clerk(
            save_snapshot=save_snapshot,
            character=char_payload,
            npcs=[n.model_dump() for n in full_state.npcs if n.known_by_player],
            user_action=user_action,
            narrative_text=narrative_text,
            narrative_pov=full_state.save.narrative_pov,
            enabled_mods=full_state.save.enabled_mods,
        )
        checks.constrain(turn.result, clerk_out)
        if turn.result.get("kind"):
            growth.settle(turn.result,clerk_out,char_payload)
        fortune.apply(turn.result,char_payload,clerk_out)
        updated_char, warnings = apply_state_patch(
            char_payload,
            clerk_out,
            enabled_mods=full_state.save.enabled_mods,
            turn_context={
                "user_action": user_action,
                "narrative_text": narrative_text,
                "time_of_day": clerk_out.time_of_day or full_state.save.time_of_day,
                "turn_index": turn_index,
            },
        )
    except Exception as exc:
        with db_session() as conn:
            begin_checked(conn, save_id, turn.expected)
            conn.execute(
                "UPDATE messages SET state_status = 'failed' WHERE id = ?",
                (msg_id,),
            )
            latest_state = load_save_full_state(conn, save_id)
        return TurnSettleResponse(
            message_id=msg_id,
            state_status="failed",
            choices=[],
            warnings=[],
            error=str(exc),
            save=latest_state.save,
            character=latest_state.character,
            npcs=latest_state.npcs,
        )

    if turn.result and clerk_out.event.get("ruling_conflict") is True:
        warnings.append("结算员发现正文可能违背程序判定。已采用规则数值，可按原骰重新生成正文。")
    choices = turn_choices(clerk_out.choices, full_state.save.quests)
    latest_state = commit_turn(save_id, turn, clerk_out, updated_char, choices, warnings)
    receipt = dice.public(turn.result) + journal(turn.state, latest_state)
    latest_state, stm_compacted = await after_commit(save_id, msg_id, latest_state, warnings)
    if turn_index > 0 and turn_index % 20 == 0:
        try:
            await to_thread(automatic_backup, save_id, turn_index)
        except Exception:
            logging.getLogger(__name__).exception("Automatic backup failed for save %s", save_id)
            warnings.append("回合已保存，但自动备份未完成。请检查磁盘空间和书架待办。")
    return TurnSettleResponse(
        message_id=msg_id,
        state_status="done",
        choices=choices,
        warnings=warnings,
        stm_compacted=stm_compacted,
        journal=receipt,
        error=None,
        save=latest_state.save,
        character=latest_state.character,
        npcs=latest_state.npcs,
    )


def confirm_manual_state(save_id: int, message_id: int):
    """Keep the current GM-edited state when a model settlement cannot be completed."""
    if save_id in _settling:
        raise HTTPException(409, "请等待结算结束")
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        check_head(conn, save_id, message_id)
        snapshot = json.dumps(build_full_state_snapshot(conn, save_id), ensure_ascii=False)
        conn.execute(
            """UPDATE messages SET state_status='done', state_snapshot_json=?
               WHERE id=? AND state_status IN ('failed','pending')""",
            (snapshot, message_id),
        )
        state = load_save_full_state(conn, save_id)
        prune_old_turn_snapshots(conn, save_id, state.save.current_turn)
        return state


async def resume_followup(save_id: int, message_id: int) -> list[str]:
    if is_settling(save_id):
        raise HTTPException(409, "正在结算，请稍后再试")
    _settling.add(save_id)
    try:
        with db_session() as conn:
            job = pending(conn, save_id)
            if not job or job["message_id"] != message_id:
                raise HTTPException(409, "该任务已完成或存档已改变")
            check_head(conn, save_id, message_id)
            state = load_save_full_state(conn, save_id)
        warnings = []
        await after_commit(save_id, message_id, state, warnings)
        return warnings
    finally:
        _settling.discard(save_id)

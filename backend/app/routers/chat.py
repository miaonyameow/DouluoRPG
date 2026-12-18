from __future__ import annotations

import json
import sqlite3
import time
from contextlib import aclosing
from typing import AsyncIterator
from typing import Annotated
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.db import db_session
from app.services.message_history import load_save_messages_list
from app.services.save_state import build_full_state_snapshot, load_save_full_state, persist_character
from app.schemas.character import CharacterCreatePayload, GMStatePatchRequest
from app.schemas.game import (
    CritiqueAnalyzeRequest, CritiqueAnalyzeResponse, CritiqueApplyRequest, CritiqueApplyResponse,
    GMEditState, MessageResponse, MessageUpdateRequest, OpeningStreamRequest, RollbackRequest,
    RollbackResponse, SaveFullStateResponse, TurnDanmakuRequest, TurnDanmakuResponse,
    TurnSettleRequest, TurnSettleResponse, TurnStreamRequest,
)
from app.schemas.world import PromptPreviewResponse
from app.services.critique_service import analyze_turn_critique, apply_turn_critique, prepare_critique
from app.services.danmaku_service import generate_turn_danmaku
from app.services.director_service import consume_director_cue
from app.services.llm_router import LLMConfigError, resolve_profile, stream_chat_events
from app.services.context_recall import agent_memories
from app.services.prompt_builder import build_opening_prompt, build_six_layer_prompt
from app.services.revision import revision, begin_checked
from app.services.turn_history import rewind
from app.services.world_simulator import advance_scene_world
from app.mods.registry import merge_douluo_overrides, normalize_all_mod_states
from app.services.state_validator import normalize_douluo_state
from app.services.turn_pipeline import TurnCheckStreamFilter, strip_leaked_turn_check
from app.services import settlement, checks, fortune


router = APIRouter(prefix="/api/saves", tags=["chat"])


def _sse_event(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.get("/{save_id}/prompt-preview", response_model=PromptPreviewResponse)
def preview_prompt(
    save_id: int,
    user_input: str = Query(default=""),
    worldbook_budget: int | None = Query(default=None, ge=400, le=20000),
) -> PromptPreviewResponse:
    with db_session() as conn:
        assembled = build_six_layer_prompt(
            conn,
            save_id=save_id,
            user_text=user_input,
            worldbook_token_budget=worldbook_budget,
        )
    return assembled.preview


def _build_empty_stream_error(
    model_name: str,
    finish_reason: str,
    reasoning_chars: int,
    cot_len: int,
) -> str:
    if finish_reason == "content_filter":
        return f"模型（{model_name}）触发内容安全拦截（finish_reason=content_filter），未返回正文，请调整输入或更换模型/中转接口后重试。"
    if finish_reason == "length":
        return (
            f"模型（{model_name}）在思考或自检阶段耗尽了 max_tokens（已收到思考 {reasoning_chars} 字、自检 {cot_len} 字），"
            "请在「设置 → API 与模型参数」调大最大回复长度（如 4096–8192）或降低思考预算后重试。"
        )
    if reasoning_chars > 0:
        return (
            f"模型（{model_name}）仅输出了 {reasoning_chars} 字内部思考流但未输出正文（finish_reason={finish_reason or '未知'}），"
            "请检查中转站对该思考模型的兼容配置，或调大 max_tokens / 关闭思考模式后重试。"
        )
    return (
        f"模型（{model_name}）未返回任何正文内容（finish_reason={finish_reason or '空流'}）。"
        "请检查 API Base URL、Key、模型名称是否有效，或尝试在设置中关闭「流式输出」排查中转站兼容性。"
    )


def _prepare_rewrite(conn: sqlite3.Connection, save_id: int, req: CritiqueApplyRequest):
    try:
        return prepare_critique(conn, save_id, req)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/{save_id}/opening/stream")
async def stream_opening_turn(save_id: int, payload: OpeningStreamRequest | None = None):
    payload = payload or OpeningStreamRequest()
    return _stream(save_id, pitch=payload.opening_pitch.strip(), directive=payload.ooc_directive)


@router.post("/{save_id}/turn/stream")
async def stream_turn(save_id: int, payload: TurnStreamRequest):
    if not payload.content.strip():
        raise HTTPException(400, "输入内容不能为空")
    return _stream(save_id, action=payload.content.strip(), directive=payload.ooc_directive)


@router.post("/{save_id}/rewrite/stream")
async def stream_rewrite(save_id: int, payload: CritiqueApplyRequest):
    if payload.mode != "rewrite_current":
        raise HTTPException(400, "重写接口仅支持当场重写")
    return _stream(save_id, rewrite=payload, directive=payload.rewrite_directive)


def _stream(save_id: int, *, action: str | None = None, pitch: str = "",
            directive: str = "", rewrite: CritiqueApplyRequest | None = None) -> StreamingResponse:
    if settlement.is_settling(save_id):
        raise HTTPException(409, "请等待当前回合结算结束")
    with db_session() as conn:
        # Project a rewrite in a short transaction and discard it before any network I/O.
        conn.execute("BEGIN IMMEDIATE" if rewrite else "BEGIN")
        expected = revision(conn, save_id)
        prior = None
        if rewrite:
            stored = conn.execute("SELECT check_json FROM messages WHERE id=? AND save_id=?",
                                  (rewrite.message_id,save_id)).fetchone()
            prior = json.loads(stored[0]) if stored else {}
            if rewrite.fate_reroll:
                head = conn.execute("SELECT id FROM messages WHERE save_id=? AND role='assistant' ORDER BY id DESC LIMIT 1",(save_id,)).fetchone()
                if not head or head[0]!=rewrite.message_id or rewrite.character_patch:
                    raise HTTPException(409,"只能重掷最新回合，不能附加角色编辑。")
            action, _ = _prepare_rewrite(conn, save_id, rewrite)
        context = load_save_full_state(conn, save_id)
        current = context.save
        latest = conn.execute(
            "SELECT state_status, plans_json FROM messages WHERE save_id=? AND role='assistant' ORDER BY id DESC LIMIT 1",
            (save_id,),
        ).fetchone()
        if action is None and (current.current_turn or latest):
            raise HTTPException(409, "已有对话，不能重复生成开场")
        if not rewrite and latest and latest["state_status"] != "done":
            raise HTTPException(409, "请先完成上一回合的结算或手动确认状态")
        try:
            resolved_profile = resolve_profile("narrator")
        except LLMConfigError as exc:
            raise HTTPException(400, str(exc)) from exc
        if action is None:
            assembled = build_opening_prompt(conn, save_id=save_id, opening_pitch_override=pitch,
                                             ooc_directive=directive.strip())
        else:
            assembled = build_six_layer_prompt(conn, save_id=save_id, user_text=action,
                                               ooc_directive=directive.strip())
        if assembled.preview.budget_error:
            raise HTTPException(400, assembled.preview.budget_error)
        next_turn = current.current_turn + 1
        from app.services import living
        life = living.load(conn,save_id)
        from app.services.bonds import willing,read_mind
        from app.services.lives import options
        if options(life)["多维关系"]:
            life["aid"]={row["name"]:willing(row,read_mind(row)) for row in conn.execute("SELECT * FROM npcs WHERE save_id=? AND known_by_player=1 AND life_status='alive' AND current_location=?",(save_id,current.current_location))}
        life["counters"]={r["name"]:read_mind(r).life.get("counter") for r in conn.execute("SELECT * FROM npcs WHERE save_id=? AND known_by_player=1 AND current_location=?",(save_id,current.current_location))}
        plans = json.loads(latest["plans_json"]) if latest else {}
        if action and prior is None:
            cached = conn.execute("SELECT result FROM pending_checks WHERE save_id=? AND turn=? AND action=?",
                                  (save_id,next_turn,"action:"+"".join(action.split()))).fetchone()
            if cached:
                prior = json.loads(cached[0])
        conn.rollback()

    sampling_overrides = assembled.sampling_params
    model_label = resolved_profile.model_name

    async def event_generator() -> AsyncIterator[str]:
        stream_filter = TurnCheckStreamFilter()
        body_chunks: list[str] = []
        reasoning_chars = 0
        finish_reason = ""
        last_status_ts = 0.0
        yield _sse_event({"type": "start", "turn_index": next_turn, "user_message_id": 0})
        yield _sse_event(
            {
                "type": "status",
                "stage": "connecting",
                "detail": f"正在连接模型接口（{model_label}）...",
            }
        )
        try:
            if action and not prior and action not in plans and checks.RISK.search(action) and not action.startswith("【成长】"):
                yield _sse_event({"type":"status","stage":"connecting","detail":"裁判正在评估风险…"})
            result = await checks.prepare(action, context, plans, prior, expected, next_turn, life)
            if rewrite and rewrite.fate_reroll:
                result = fortune.reroll(context,prior,action,expected,next_turn,rewrite.message_id)
            if result:
                messages = [dict(m) for m in assembled.messages]
                # Keep one leading system message for providers with strict role order.
                if messages[0]["role"]=="system":
                    messages[0]["content"]+="\n"+checks.instruction(result)
                else:
                    messages.insert(0,{"role":"system","content":checks.instruction(result)})
            else:
                messages = assembled.messages
            events = stream_chat_events("narrator", messages, sampling_overrides=sampling_overrides)
            async with aclosing(events):
                async for kind, chunk_text in events:
                    now = time.monotonic()
                    if kind == "reasoning":
                        reasoning_chars += len(chunk_text)
                        if not body_chunks and (now - last_status_ts >= 0.7 or reasoning_chars == len(chunk_text)):
                            last_status_ts = now
                            yield _sse_event(
                                {
                                    "type": "status",
                                    "stage": "thinking",
                                    "detail": f"模型深度思考中（已接收 {reasoning_chars} 字思考流）...",
                                }
                            )
                    elif kind == "finish":
                        finish_reason = chunk_text
                    elif kind == "content":
                        visible = stream_filter.feed(chunk_text)
                        if visible:
                            body_chunks.append(visible)
                            yield _sse_event({"type": "delta", "content": visible})
                        elif not body_chunks and stream_filter.state == "in_check" and now - last_status_ts >= 0.6:
                            last_status_ts = now
                            yield _sse_event(
                                {
                                    "type": "status",
                                    "stage": "turn_check",
                                    "detail": f"正在进行信息迷雾与规则自检（已生成 {stream_filter.cot_length} 字）...",
                                }
                            )

            tail = stream_filter.flush()
            if tail:
                body_chunks.append(tail)
                yield _sse_event({"type": "delta", "content": tail})

            full_text, cot_log = strip_leaked_turn_check("".join(body_chunks), stream_filter.cot_log)
            if stream_filter.state == "in_check":
                yield _sse_event({"type": "error", "message": "模型输出未完成，原剧情已保留，请重试或调整输出上限。"})
                return
            if not full_text:
                yield _sse_event(
                    {
                        "type": "error",
                        "message": _build_empty_stream_error(
                            model_label, finish_reason, reasoning_chars, len(cot_log)
                        ),
                    }
                )
                return

            # A provider may end its HTTP stream cleanly after a partial delta.
            # Only an explicit normal finish authorizes replacing persisted history.
            if finish_reason != "stop":
                reason = {
                    "length": "模型达到输出上限，请调大最大回复长度后重试。",
                    "content_filter": "模型中止了正文输出，请调整输入后重试。",
                    "": "模型未返回完成标记，请检查接口或关闭流式输出后重试。",
                }.get(finish_reason, "模型未正常完成正文，请重试。")
                yield _sse_event({"type": "error", "message": "原剧情已保留。" + reason})
                return

            with db_session() as conn:
                begin_checked(conn, save_id, expected)
                notices = []
                if rewrite:
                    _, notices = _prepare_rewrite(conn, save_id, rewrite)
                if pitch:
                    conn.execute("UPDATE saves SET opening_pitch=? WHERE id=?", (pitch, save_id))
                pre = json.dumps(build_full_state_snapshot(conn, save_id), ensure_ascii=False)
                user_id = 0
                if action is not None:
                    user_id = conn.execute(
                        """INSERT INTO messages (save_id, turn_index, role, content, state_snapshot_json)
                           VALUES (?, ?, 'user', ?, ?)""",
                        (save_id, next_turn, action, pre),
                    ).lastrowid
                assistant_msg_id = conn.execute(
                    """INSERT INTO messages (save_id, turn_index, role, content,
                              opening_snapshot_json, state_status, cot_log)
                       VALUES (?, ?, 'assistant', ?, ?, 'pending', ?)""",
                    (save_id, next_turn, full_text, pre if action is None else "{}", cot_log),
                ).lastrowid
                conn.execute("UPDATE messages SET check_json=? WHERE id=?",
                             (json.dumps(result,ensure_ascii=False),assistant_msg_id))
                conn.execute("DELETE FROM pending_checks WHERE save_id=? AND turn>=?",(save_id,next_turn))
                consume_director_cue(conn, save_id)
                conn.execute(
                    """UPDATE saves SET current_turn=?, pending_critique_directive='',
                       updated_at=CURRENT_TIMESTAMP WHERE id=?""", (next_turn, save_id),
                )

            yield _sse_event(
                {
                    "type": "done",
                    "turn_index": next_turn,
                    "assistant_message_id": assistant_msg_id,
                    "user_message_id": user_id,
                    "notices": notices,
                    "content": full_text,
                    "cot_log": cot_log,
                    "state_status": "pending",
                }
            )
        except HTTPException as exc:
            yield _sse_event({"type": "error", "message": exc.detail})
        except Exception as exc:
            yield _sse_event({"type": "error", "message": f"模型调用失败（{model_label}）：{exc}"})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{save_id}/turn/settle", response_model=TurnSettleResponse)
async def settle_turn(save_id: int, payload: TurnSettleRequest | None = None) -> TurnSettleResponse:
    return await settlement.settle_turn(save_id, payload)


@router.post("/{save_id}/turn/confirm/{message_id}", response_model=SaveFullStateResponse)
def confirm_manual_state(save_id: int, message_id: int):
    return settlement.confirm_manual_state(save_id, message_id)


@router.post("/{save_id}/turn/danmaku", response_model=TurnDanmakuResponse)
async def generate_danmaku_for_turn(
    save_id: int,
    payload: TurnDanmakuRequest | None = None,
) -> TurnDanmakuResponse:
    target_msg_id = payload.message_id if payload else None

    with db_session() as conn:
        full_state = load_save_full_state(conn, save_id)
        if not full_state.save.enable_danmaku:
            raise HTTPException(status_code=400, detail="当前存档已关闭弹幕功能")

        if target_msg_id is not None:
            asst_row = conn.execute(
                "SELECT id, content FROM messages WHERE id = ? AND save_id = ? AND role = 'assistant'",
                (target_msg_id, save_id),
            ).fetchone()
        else:
            asst_row = conn.execute(
                """
                SELECT id, content FROM messages
                WHERE save_id = ? AND role = 'assistant'
                ORDER BY id DESC LIMIT 1
                """,
                (save_id,),
            ).fetchone()

        if asst_row is None:
            raise HTTPException(status_code=404, detail="未找到可生成弹幕的剧情回复")

        facts = agent_memories(conn, save_id, "danmaku", asst_row["content"][:800])
        latest_hem = facts[0]["summary_text"] if facts else ""
        msg_id = int(asst_row["id"])
        narrative_text = str(asst_row["content"] or "")

    try:
        bundle = await generate_turn_danmaku(
            era=full_state.save.era,
            protagonist_name=full_state.character.name,
            npc_names=[n.name for n in full_state.npcs if n.known_by_player],
            latest_hem=latest_hem,
            narrative_text=narrative_text,
        )
    except LLMConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"弹幕生成失败：{exc}") from exc

    with db_session() as conn:
        conn.execute(
            "UPDATE messages SET danmaku_json = ? WHERE id = ?",
            (bundle.model_dump_json(), msg_id),
        )

    return TurnDanmakuResponse(message_id=msg_id, danmaku=bundle)


@router.post("/{save_id}/rollback", response_model=RollbackResponse)
def rollback_save(save_id: int, payload: RollbackRequest,
                  message_limit: Annotated[int | None, Query(ge=1, le=100)] = None) -> RollbackResponse:
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        result = rewind(conn, save_id, payload.target_turn, before=payload.mode == "before_turn")
        latest = load_save_full_state(conn, save_id)
        return RollbackResponse(
            restored_turn=result.turn,
            deleted_messages=result.deleted_messages,
            deleted_memories=result.deleted_memories,
            regenerated_user_text=result.user_text,
            save=latest.save,
            character=latest.character,
            npcs=latest.npcs,
            messages=load_save_messages_list(conn, save_id, limit=message_limit),
        )


@router.get("/{save_id}/gm-state", response_model=GMEditState)
def get_gm_state(save_id: int) -> GMEditState:
    """Keep the editor's version and draft in the same SQLite read snapshot."""
    with db_session() as conn:
        conn.execute("BEGIN")
        state = load_save_full_state(conn, save_id)
        return GMEditState(save=state.save, character=state.character, revision=revision(conn, save_id))


@router.patch("/{save_id}/gm-state", response_model=SaveFullStateResponse)
def gm_patch_state(save_id: int, payload: GMStatePatchRequest) -> SaveFullStateResponse:
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if payload.expected_revision is not None and revision(conn, save_id) != payload.expected_revision:
            raise HTTPException(409, "编辑期间存档已变更。修改尚未保存，请保留草稿并重新打开 GM 编辑。")
        full_state = load_save_full_state(conn, save_id)
        char = CharacterCreatePayload.model_validate(
            full_state.character.model_dump(exclude={"id", "save_id"})
        )

        if payload.name is not None:
            char.name = payload.name
        if payload.title is not None:
            char.title = payload.title
        if payload.long_lore is not None:
            char.long_lore = payload.long_lore
        if payload.profile is not None:
            char.profile = payload.profile
        if payload.avatar_config is not None:
            char.avatar_config = payload.avatar_config
        if payload.soul_bones is not None:
            char.soul_bones = payload.soul_bones
        if payload.special_talents is not None:
            char.special_talents = payload.special_talents
        if payload.status_tags is not None:
            char.status_tags = payload.status_tags
        if payload.mod_states is not None:
            char.mod_states = payload.mod_states
        if full_state.save.enabled_mods:
            char.mod_states = normalize_all_mod_states(full_state.save.enabled_mods, char.mod_states, char)
        override = merge_douluo_overrides(full_state.save.enabled_mods, char, char.mod_states)
        if payload.enable_douluo is not None:
            char.enable_douluo = payload.enable_douluo
        if payload.douluo_state is not None:
            char.douluo_state = normalize_douluo_state(payload.douluo_state, override)
        elif char.enable_douluo:
            char.douluo_state = normalize_douluo_state(char.douluo_state, override)
        if full_state.save.enabled_mods:
            char.mod_states = normalize_all_mod_states(full_state.save.enabled_mods, char.mod_states, char)
        if payload.gold_coins is not None:
            char.gold_coins = max(0, payload.gold_coins)
        if payload.categorized_inventory is not None:
            char.categorized_inventory = payload.categorized_inventory

        persist_character(conn, save_id, char)

        conn.execute(
            """
            UPDATE saves
            SET "current_date" = COALESCE(?, saves."current_date"),
                time_of_day = COALESCE(?, time_of_day),
                season = COALESCE(?, season),
                weather = COALESCE(?, weather),
                current_location = COALESCE(?, current_location),
                scene_summary = COALESCE(?, scene_summary),
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """,
            (
                (payload.current_date or "").strip() or None if payload.current_date is not None else None,
                payload.time_of_day,
                payload.season,
                payload.weather,
                payload.current_location,
                payload.scene_summary,
                save_id,
            ),
        )

        # GM date changes correct the calendar, they don't grant days of training.
        if payload.current_location is not None or payload.current_date is not None:
            advance_scene_world(conn, save_id, era=full_state.save.era, advance_events=False,
                                date=(payload.current_date or "").strip() or full_state.save.current_date)
        return load_save_full_state(conn, save_id)


@router.post("/{save_id}/critique/analyze", response_model=CritiqueAnalyzeResponse)
async def critique_analyze(
    save_id: int,
    payload: CritiqueAnalyzeRequest,
) -> CritiqueAnalyzeResponse:
    """Analyze player's critique of an AI narrative message and propose editable patches."""
    try:
        return await analyze_turn_critique(save_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{save_id}/critique/apply", response_model=CritiqueApplyResponse)
def critique_apply(
    save_id: int,
    payload: CritiqueApplyRequest,
    message_limit: Annotated[int | None, Query(ge=1, le=100)] = None,
) -> CritiqueApplyResponse:
    """Apply player-confirmed memory/worldbook/character/NPC patches and optionally roll back for rewrite."""
    try:
        return apply_turn_critique(save_id, payload, message_limit=message_limit)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/{save_id}/messages/{message_id}", response_model=MessageResponse)
def update_message_content(
    save_id: int,
    message_id: int,
    payload: MessageUpdateRequest,
) -> MessageResponse:
    """Edit a persisted AI or user message's body text (and optionally its hidden <turn_check> cot_log)."""
    cleaned_content = payload.content.strip()
    if not cleaned_content:
        raise HTTPException(status_code=400, detail="消息正文不能为空")

    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT id, cot_log FROM messages WHERE id = ? AND save_id = ?",
            (message_id, save_id),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="目标消息不存在")

        next_cot = payload.cot_log if payload.cot_log is not None else (row["cot_log"] or "")
        conn.execute(
            """UPDATE messages SET content = ?, cot_log = ?, favorite_text = '' WHERE id = ? AND save_id = ?""",
            (cleaned_content, next_cot, message_id, save_id),
        )
        conn.execute(
            "UPDATE saves SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (save_id,),
        )
        all_msgs = load_save_messages_list(conn, save_id, message_id=message_id)

    updated = next((m for m in all_msgs if m.id == message_id), None)
    if updated is None:
        raise HTTPException(status_code=404, detail="更新后未找到目标消息")
    return updated

@router.get("/{save_id}/growth")
def growth_sheet(save_id: int):
    from app.services.attributes import sheet
    with db_session() as conn:
        conn.execute("BEGIN")
        state = load_save_full_state(conn, save_id)
        from app.services.growth import cards
        row=conn.execute("SELECT check_json FROM messages WHERE save_id=? AND role='assistant' ORDER BY id DESC LIMIT 1",(save_id,)).fetchone()
        g=state.character.douluo_state.growth
        history = []
        for item in conn.execute("""SELECT turn_index,check_json FROM messages WHERE save_id=?
                AND role='assistant' AND check_json!='{}' AND state_status='done' ORDER BY id DESC""",(save_id,)):
            result=json.loads(item["check_json"])
            if result.get("faces") and not result.get("hidden"):
                history.append(dict(turn=item["turn_index"],text=checks.dice.public(result)[0]))
                if len(history)==30:
                    break
        return dict(enabled=state.character.enable_douluo,history=history,difficulty=g.difficulty,revision=revision(conn,save_id),fate=g.fate, reroll=state.save.current_turn if row and g.fate and fortune.eligible(json.loads(row[0])) else 0,
                    cards=list(cards(state)), fatigue=state.character.douluo_state.growth.fatigue,
                    stats=sheet(state), level=state.character.douluo_state.soul_power)

@router.put("/{save_id}/growth/difficulty")
def change_difficulty(save_id: int, name: str, expected: int):
    if name not in ("剧情","标准","硬核"):
        raise HTTPException(422,"未知难度")
    with db_session() as conn:
        begin_checked(conn,save_id,expected)
        if settlement.is_settling(save_id) or conn.execute(
            "SELECT 1 FROM messages WHERE save_id=? AND state_status!='done'",(save_id,)
        ).fetchone():
            raise HTTPException(409,"请先完成当前回合")
        hero=load_save_full_state(conn,save_id).character
        hero.douluo_state.growth.difficulty=name
        persist_character(conn,save_id,hero)
    return growth_sheet(save_id)

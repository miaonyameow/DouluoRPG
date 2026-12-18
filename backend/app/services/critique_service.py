from __future__ import annotations

import json
import sqlite3
from typing import Any

from app.services.context_recall import agent_memories
from app.services.events import event_info
from app.services.memory_service import VISIBLE_MEMORY
from app.db import db_session
from app.services.message_history import load_save_messages_list
from app.services.save_state import (
    load_save_full_state,
    persist_character,
)
from app.schemas.character import CharacterCreatePayload
from app.schemas.game import (
    CritiqueAnalyzeRequest,
    CritiqueAnalyzeResponse,
    CritiqueApplyRequest,
    CritiqueApplyResponse,
    CritiqueCharacterPatch,
    CritiqueMemoryPatch,
    CritiqueNpcPatch,
    CritiqueWorldbookPatch,
)
from app.services.turn_history import rewind
from app.services.llm_router import chat_completion
from app.services.state_validator import extract_and_clean_json


async def analyze_turn_critique(
    save_id: int,
    req: CritiqueAnalyzeRequest,
) -> CritiqueAnalyzeResponse:
    """Inspect a narrative message + player feedback and propose structured edits to
    memories, save-scoped worldbook entries, character/NPC states, and rewrite directive."""
    with db_session() as conn:
        full_state = load_save_full_state(conn, save_id)
        if req.message_id is not None:
            asst_row = conn.execute(
                "SELECT * FROM messages WHERE id = ? AND save_id = ? AND role = 'assistant'",
                (req.message_id, save_id),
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
            raise ValueError("未找到可评价的 AI 正文消息")

        msg_id = int(asst_row["id"])
        turn_index = int(asst_row["turn_index"])
        narrative_text = str(asst_row["content"] or "")

        mem_rows = agent_memories(conn, save_id, "critique", req.feedback + " #" + str(turn_index))

        wb_rows = conn.execute(
            """
            SELECT id, save_id, layer, era_visibility, title, keywords_json, content, priority
            FROM worldbook_entries
            WHERE save_id = ? OR save_id IS NULL
            ORDER BY CASE WHEN save_id IS NOT NULL THEN 0 ELSE 1 END, priority DESC, id DESC
            LIMIT 25
            """,
            (save_id,),
        ).fetchall()

    memories_ctx = [
        {
            "id": int(r["id"]),
            "type": r["memory_type"],
            "turns": f"{r['start_turn']}-{r['end_turn']}",
            "date": r["event_date"],
            "location": r["location"],
            "text": r["summary_text"],
        }
        for r in mem_rows
    ]
    wb_ctx = [
        {
            "id": int(r["id"]),
            "scope": "save" if r["save_id"] is not None else "global",
            "layer": r["layer"],
            "title": r["title"],
            "content": str(r["content"] or "")[:240],
        }
        for r in wb_rows
    ]
    npcs_ctx = [
        {
            "name": n.name,
            "identity": n.identity,
            "power_desc": n.power_desc,
            "relationship": n.relationship,
            "life_status": n.life_status,
            "notes": n.notes[:180],
        }
        for n in full_state.npcs[:20]
    ]

    system_prompt = (
        "你是《斗罗大陆》AI 跑团游戏的【剧情监修与设定纠偏顾问】。\n"
        "玩家指出了刚生成的剧情正文中存在的不合理、设定记错（例如角色武魂/魂环/关系/地点错误）、遗忘前情、逻辑漏洞或文风偏差。\n"
        "请你结合当前正文、记忆条目、世界书与角色/NPC 档案，输出一份**严格 JSON 格式的精准修正方案**，供玩家逐项勾选确认。\n"
        "【原则】\n"
        "1. 只输出一个合法 JSON 对象，不要包含额外解释。\n"
        "2. 仅在确实需要修补长期记忆/世界书/NPC档案时才生成对应补丁，避免无意义的冗余条目。\n"
        "   - 若 AI 忘记了重要事实或设定冲突，可新增或修改 `HEM` 永久记忆，或新增/修改一条当前存档世界书词条。\n"
        "   - 若某条 STM/LTM/HEM 记忆本身记错了事实，使用 `action: \"update\"` 并填准确的 `memory_id`。\n"
        "   - 若仅是单轮推演或描写不合理，只需给出精准的 `rewrite_directive` 即可，其余补丁数组留空。\n"
        "3. `rewrite_directive` 必须具体、可执行（80–260 字），明确告诉叙事作家应该如何修正，以及严禁再犯哪些错误。\n"
        "【输出 JSON Schema】\n"
        "{\n"
        '  "diagnosis": "简明诊断问题根因（1-2句话）",\n'
        '  "rewrite_directive": "给叙事作家的最高优先级正文纠偏指令",\n'
        '  "memory_patches": [\n'
        '    {"action": "update|create|delete", "memory_id": null, "memory_type": "HEM|LTM|STM", "event_date": "", "location": "", "summary_text": "修正后的记忆内容", "reason": "修改原因"}\n'
        "  ],\n"
        '  "worldbook_patches": [\n'
        '    {"action": "update|create", "entry_id": null, "layer": "universe|era|dynamic", "era_visibility": "public|secret_truth", "title": "词条标题", "keywords": ["关键词1"], "content": "修正后的完整设定内容", "priority": 150, "reason": "修改原因"}\n'
        "  ],\n"
        '  "character_patch": null,\n'
        '  "npc_patches": [\n'
        '    {"name": "NPC名", "identity": null, "power_desc": null, "relationship": null, "life_status": null, "notes_append": "补充事实纠偏", "reason": "原因"}\n'
        "  ]\n"
        "}"
    )

    user_prompt = json.dumps(
        {
            "mode": req.mode,
            "player_feedback": req.feedback.strip(),
            "target_turn": turn_index,
            "target_narrative": narrative_text[:3500],
            "save_meta": {
                "era": full_state.save.era,
                "current_date": full_state.save.current_date,
                "current_location": full_state.save.current_location,
            },
            "character_summary": {
                "name": full_state.character.name,
                "title": full_state.character.title,
                "status_tags": full_state.character.status_tags,
                "martial_souls": [ms.model_dump() for ms in full_state.character.douluo_state.martial_souls],
                "long_lore_excerpt": full_state.character.long_lore[:1000],
            },
            "existing_memories": memories_ctx,
            "existing_worldbook_sample": wb_ctx,
            "npcs": npcs_ctx,
        },
        ensure_ascii=False,
    )

    used_fallback = False
    try:
        raw = await chat_completion(
            "world_director",
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.25,
        )
        data = extract_and_clean_json(raw)
        if not isinstance(data, dict):
            raise ValueError("监修返回非 JSON 对象")
    except Exception:
        used_fallback = True
        fb = req.feedback.strip()
        data = {
            "diagnosis": "已根据玩家评价生成直接纠偏方案（未调用到后台模型或解析回退）。",
            "rewrite_directive": f"【玩家直接纠偏要求】请严格按照以下指正修改并推进剧情，严禁重复之前的错误：{fb}",
            "memory_patches": [
                {
                    "action": "create",
                    "memory_id": None,
                    "memory_type": "HEM",
                    "event_date": full_state.save.current_date,
                    "location": full_state.save.current_location,
                    "summary_text": f"【设定纠偏】{fb}",
                    "reason": "将玩家指正固化为永久记忆以防遗忘",
                }
            ],
            "worldbook_patches": [],
            "character_patch": None,
            "npc_patches": [],
        }

    mem_patches: list[CritiqueMemoryPatch] = []
    for item in data.get("memory_patches") or []:
        if isinstance(item, dict) and (item.get("summary_text") or item.get("action") == "delete"):
            try:
                mem_patches.append(CritiqueMemoryPatch.model_validate(item))
            except Exception:
                pass

    wb_patches: list[CritiqueWorldbookPatch] = []
    for item in data.get("worldbook_patches") or []:
        if isinstance(item, dict) and item.get("title") and item.get("content"):
            try:
                wb_patches.append(CritiqueWorldbookPatch.model_validate(item))
            except Exception:
                pass

    char_patch: CritiqueCharacterPatch | None = None
    if isinstance(data.get("character_patch"), dict):
        try:
            cp = CritiqueCharacterPatch.model_validate(data["character_patch"])
            if cp.summary_note or cp.status_tags_add or cp.status_tags_remove or cp.long_lore_append:
                char_patch = cp
        except Exception:
            pass

    npc_patches: list[CritiqueNpcPatch] = []
    for item in data.get("npc_patches") or []:
        if isinstance(item, dict) and item.get("name"):
            try:
                npc_patches.append(CritiqueNpcPatch.model_validate(item))
            except Exception:
                pass

    return CritiqueAnalyzeResponse(
        message_id=msg_id,
        turn_index=turn_index,
        mode=req.mode,
        diagnosis=str(data.get("diagnosis") or "已生成纠偏方案。").strip(),
        rewrite_directive=str(
            data.get("rewrite_directive") or f"请严格按照玩家反馈进行修正：{req.feedback.strip()}"
        ).strip(),
        memory_patches=mem_patches,
        worldbook_patches=wb_patches,
        character_patch=char_patch,
        npc_patches=npc_patches,
        used_fallback=used_fallback,
    )


def _apply_patches_in_tx(
    conn: sqlite3.Connection,
    *,
    save_id: int,
    era: str,
    current_date: str,
    current_location: str,
    req: CritiqueApplyRequest,
) -> list[str]:
    summary: list[str] = []

    # 1. Memory patches
    for mp in req.memory_patches:
        if mp.action == "delete" and mp.memory_id is not None:
            cur = conn.execute(
                f"DELETE FROM memory_summaries WHERE id = ? AND save_id = ? AND {VISIBLE_MEMORY}",
                (mp.memory_id, save_id),
            )
            if cur.rowcount > 0:
                summary.append(f"已删除错误记忆 #{mp.memory_id}")
            else:
                summary.append(f"记忆 #{mp.memory_id} 在目标时间点不存在，未重复删除。")
        elif mp.action == "update" and mp.memory_id is not None and mp.summary_text.strip():
            old = conn.execute(f"SELECT event_json FROM memory_summaries WHERE id=? AND save_id=? AND {VISIBLE_MEMORY}",
                               (mp.memory_id, save_id)).fetchone()
            if not old:
                raise ValueError(f"目标快照中无可编辑的记忆 #{mp.memory_id}")
            info = event_info(old)
            # Do not reintroduce a corrected assertion through generated event labels.
            info.title, info.people, info.consequence, info.from_turn = "", [], "", False
            if mp.memory_type == "HEM":
                info.pending = info.resolved = False
            cur = conn.execute(
                """UPDATE memory_summaries
                   SET source_json='[]', event_json=?, summary_text=?, memory_type=?, updated_at=CURRENT_TIMESTAMP
                   WHERE id=? AND save_id=?""",
                (info.model_dump_json(), mp.summary_text.strip(), mp.memory_type, mp.memory_id, save_id),
            )
            if cur.rowcount > 0:
                summary.append(f"已修正 {mp.memory_type} 记忆 #{mp.memory_id}")
            else:
                raise ValueError(f"目标快照中无记忆 #{mp.memory_id}，请取消该项或选用下回合纠偏。")
        elif mp.summary_text.strip():
            conn.execute(
                """
                INSERT INTO memory_summaries (
                    save_id, start_turn, end_turn, summary_text, memory_type, event_date, location
                ) VALUES (?, 0, 0, ?, ?, ?, ?)
                """,
                (
                    save_id,
                    mp.summary_text.strip(),
                    mp.memory_type,
                    mp.event_date.strip() or current_date,
                    mp.location.strip() or current_location,
                ),
            )
            summary.append(f"已新增 {mp.memory_type} 纠偏记忆：{mp.summary_text.strip()[:36]}")

    # 2. Save-scoped Worldbook patches (never mutate global entries directly)
    for wp in req.worldbook_patches:
        title = wp.title.strip()
        content = wp.content.strip()
        if not title or not content:
            continue
        keywords = [str(k).strip() for k in (wp.keywords or []) if str(k).strip()] or [title[:8]]
        if wp.action == "update" and wp.entry_id is not None:
            existing = conn.execute(
                "SELECT id, save_id FROM worldbook_entries WHERE id = ?",
                (wp.entry_id,),
            ).fetchone()
            if existing is not None and existing["save_id"] == save_id:
                conn.execute(
                    """
                    UPDATE worldbook_entries
                    SET title = ?, keywords_json = ?, content = ?, layer = ?, era_visibility = ?, priority = ?
                    WHERE id = ? AND save_id = ?
                    """,
                    (
                        title,
                        json.dumps(keywords, ensure_ascii=False),
                        content,
                        wp.layer,
                        wp.era_visibility,
                        max(50, min(200, int(wp.priority or 150))),
                        wp.entry_id,
                        save_id,
                    ),
                )
                summary.append(f"已更新当前存档世界书：《{title}》")
                continue

        # Create or clone as high-priority save-scoped entry
        conn.execute(
            """
            INSERT INTO worldbook_entries (
                save_id, layer, era_scope, era_visibility, title, keywords_json, content, enabled, priority
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                save_id,
                wp.layer,
                era,
                wp.era_visibility,
                title,
                json.dumps(keywords, ensure_ascii=False),
                content,
                max(50, min(200, int(wp.priority or 155))),
            ),
        )
        summary.append(f"已写入当前存档世界书：《{title}》")

    # 3. Character patch
    if req.character_patch is not None:
        cp = req.character_patch
        full_now = load_save_full_state(conn, save_id)
        char = CharacterCreatePayload.model_validate(
            full_now.character.model_dump(exclude={"id", "save_id"})
        )
        changed = False
        tags = list(char.status_tags)
        for t in cp.status_tags_remove:
            if t in tags:
                tags.remove(t)
                changed = True
        for t in cp.status_tags_add:
            if t.strip() and t.strip() not in tags:
                tags.append(t.strip())
                changed = True
        char.status_tags = tags
        if cp.long_lore_append.strip():
            char.long_lore = (char.long_lore.rstrip() + "\n\n【玩家纠偏补充】" + cp.long_lore_append.strip()).strip()
            changed = True
        if changed:
            persist_character(conn, save_id, char)
            summary.append(f"已更新主角档案：{cp.summary_note or '状态/设定已同步'}")

    # 4. NPC patches
    for np in req.npc_patches:
        name = np.name.strip()
        if not name:
            continue
        row = conn.execute(
            "SELECT * FROM npcs WHERE save_id = ? AND name = ?",
            (save_id, name),
        ).fetchone()
        if row is not None:
            old_notes = str(row["notes"] or "")
            new_notes = (
                f"{old_notes}\n[纠偏] {np.notes_append.strip()}".strip()
                if np.notes_append.strip()
                else old_notes
            )
            conn.execute(
                """
                UPDATE npcs
                SET identity = COALESCE(?, identity),
                    power_desc = COALESCE(?, power_desc),
                    relationship = COALESCE(?, relationship),
                    life_status = COALESCE(?, life_status),
                    notes = ?
                WHERE id = ?
                """,
                (
                    np.identity,
                    np.power_desc,
                    np.relationship,
                    np.life_status,
                    new_notes,
                    row["id"],
                ),
            )
            summary.append(f"已修正 NPC「{name}」档案")
        else:
            conn.execute(
                """
                INSERT INTO npcs (
                    save_id, name, identity, power_desc, affinity, relationship,
                    life_status, known_by_player, notes, current_location
                ) VALUES (?, ?, ?, ?, 0, ?, ?, 1, ?, ?)
                """,
                (
                    save_id,
                    name,
                    np.identity or "",
                    np.power_desc or "",
                    np.relationship or "初识",
                    np.life_status or "alive",
                    np.notes_append.strip(),
                    current_location,
                ),
            )
            summary.append(f"已补充 NPC「{name}」档案")

    return summary


def prepare_critique(conn: sqlite3.Connection, save_id: int, req: CritiqueApplyRequest) -> tuple[str | None, list[str]]:
    row = conn.execute(
        "SELECT turn_index FROM messages WHERE id=? AND save_id=? AND role='assistant'",
        (req.message_id, save_id),
    ).fetchone()
    if row is None:
        raise ValueError("目标消息不存在")
    rewrite_user_text = None
    if req.mode == "rewrite_current":
        rewrite_user_text = rewind(conn, save_id, row["turn_index"], before=True).user_text
    state = load_save_full_state(conn, save_id).save
    directive = req.rewrite_directive.strip()
    applied_summary = _apply_patches_in_tx(
        conn, save_id=save_id, era=state.era, current_date=state.current_date,
        current_location=state.current_location, req=req,
    )
    if req.mode == "next_turn" and directive:
        conn.execute(
            "UPDATE saves SET pending_critique_directive = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (directive, save_id),
        )
        applied_summary.append("已写入下一回合最高优先级正文纠偏指令")
    return rewrite_user_text, applied_summary


def apply_turn_critique(save_id: int, req: CritiqueApplyRequest, *, message_limit: int | None = None) -> CritiqueApplyResponse:
    """Legacy two-step API. The built-in player uses transactional /rewrite/stream."""
    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        rewrite_user_text, applied_summary = prepare_critique(conn, save_id, req)
        latest = load_save_full_state(conn, save_id)
        msgs = load_save_messages_list(conn, save_id, limit=message_limit)
    needs_rewrite = req.mode == "rewrite_current"
    is_opening_rewrite = needs_rewrite and rewrite_user_text is None
    directive = req.rewrite_directive.strip()
    return CritiqueApplyResponse(
        applied_summary=applied_summary or ["已记录纠偏指令"],
        mode=req.mode,
        needs_rewrite=needs_rewrite,
        is_opening_rewrite=is_opening_rewrite,
        rewrite_user_text=rewrite_user_text,
        rewrite_ooc_directive=directive,
        save=latest.save,
        character=latest.character,
        npcs=latest.npcs,
        messages=msgs,
    )

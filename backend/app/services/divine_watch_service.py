from __future__ import annotations

import json
import logging
import re
import sqlite3
from typing import Any

from app.mods.registry import divine_context
from app.services.context_recall import agent_memories
from app.services import settlement_jobs
from app.services.revision import revision, begin_checked
from app.db import db_session
from app.schemas.director import DivineWatchLogItem, DivineWatchState
from app.services.llm_router import chat_completion
from app.services.state_validator import extract_and_clean_json

logger = logging.getLogger(__name__)

DIVINE_WATCH_TIERS: list[tuple[int, int, str]] = [
    (0, 19, "静观其变"),
    (20, 44, "微起疑心·暗中试探"),
    (45, 69, "代理人干预"),
    (70, 89, "神谕压制·强行纠偏"),
    (90, 100, "撕破脸皮·亲自下场"),
]

RAW_LOG_CONSOLIDATE_THRESHOLD = 4
MAX_DIVINE_WATCH_LOGS = 6


def _tier_from_score(score: int) -> tuple[int, str]:
    clamped = max(0, min(100, int(score)))
    for idx, (lo, hi, label) in enumerate(DIVINE_WATCH_TIERS):
        if lo <= clamped <= hi:
            return idx, label
    return 4, DIVINE_WATCH_TIERS[-1][2]


def _text_overlap_ratio(a: str, b: str) -> float:
    sa = {ch for ch in (a or "").strip() if not ch.isspace() and ch not in "，。！？、；：（）「」“”‘’…—·"}
    sb = {ch for ch in (b or "").strip() if not ch.isspace() and ch not in "，。！？、；：（）「」“”‘’…—·"}
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / max(1, min(len(sa), len(sb)))


def rollback_divine_watch_to_turn(raw_json: str, restored_turn: int) -> str:
    """
    Fallback rollback for legacy turn snapshots that did not capture `divine_watch_json`:
    drops observation logs created after `restored_turn`, subtracts their `deviation_delta`,
    and recomputes tier / last_check metadata.
    """
    try:
        parsed = json.loads(raw_json or "{}")
        if not isinstance(parsed, dict) or not parsed:
            return raw_json or "{}"
    except json.JSONDecodeError:
        return raw_json or "{}"

    raw_logs = parsed.get("logs")
    if not isinstance(raw_logs, list):
        return raw_json or "{}"

    kept: list[dict[str, Any]] = []
    removed_delta = 0
    for item in raw_logs:
        if not isinstance(item, dict):
            continue
        t = int(item.get("turn") or 0)
        if t <= restored_turn:
            kept.append(item)
        else:
            removed_delta += int(item.get("deviation_delta") or 0)

    if len(kept) == len(raw_logs) and int(parsed.get("last_check_turn") or 0) <= restored_turn:
        return raw_json or "{}"

    cur_score = int(parsed.get("deviation_score", 8) or 0)
    next_score = max(0, min(100, cur_score - removed_delta)) if kept else 8
    next_tier, next_label = _tier_from_score(next_score)

    parsed["deviation_score"] = next_score
    parsed["tier"] = next_tier
    parsed["tier_label"] = next_label
    parsed["logs"] = kept
    if kept:
        newest = kept[0]
        parsed["last_check_turn"] = int(newest.get("turn") or restored_turn)
        parsed["last_check_date"] = str(newest.get("date") or "")
        parsed["narrator_directive"] = str(newest.get("intervention_action") or "")
    else:
        parsed["last_check_turn"] = 0
        parsed["last_check_date"] = ""
        parsed["narrator_directive"] = ""
        parsed["active_agents"] = []
    return json.dumps(parsed, ensure_ascii=False)


def load_divine_watch_state(conn: sqlite3.Connection, save_row: sqlite3.Row) -> DivineWatchState | None:
    """Load Douluo 2 Tang San Divine Realm Surveillance state (returns None for non-douluo_2 eras)."""
    era = str(save_row["era"] or "")
    if era != "douluo_2":
        return None
    rkeys = save_row.keys()
    enabled = bool(save_row["divine_watch_enabled"]) if "divine_watch_enabled" in rkeys else True
    raw_json = str(save_row["divine_watch_json"] or "{}") if "divine_watch_json" in rkeys else "{}"
    try:
        parsed = json.loads(raw_json)
        if not isinstance(parsed, dict):
            parsed = {}
    except json.JSONDecodeError:
        parsed = {}

    score = max(0, min(100, int(parsed.get("deviation_score", 8) or 0)))
    tier, label = _tier_from_score(score)
    raw_logs = parsed.get("logs") if isinstance(parsed.get("logs"), list) else []
    logs: list[DivineWatchLogItem] = []
    for item in raw_logs[:20]:
        if isinstance(item, dict) and item.get("id"):
            try:
                logs.append(DivineWatchLogItem.model_validate(item))
            except Exception:
                pass

    return DivineWatchState(
        enabled=enabled,
        deviation_score=score,
        tier=tier,
        tier_label=label,
        active_agents=[str(x) for x in (parsed.get("active_agents") or []) if str(x).strip()][:8],
        last_check_date=str(parsed.get("last_check_date") or ""),
        last_check_turn=int(parsed.get("last_check_turn") or 0),
        narrator_directive=str(parsed.get("narrator_directive") or ""),
        shielded_by_truesight=bool(parsed.get("shielded_by_truesight", False)),
        logs=logs,
    )


def build_divine_watch_prompt_block(
    dw: DivineWatchState | None,
    *,
    notes: list[str] | None = None,
) -> str:
    """Build L4 narrator guidance for Douluo 2 Tang San's God Realm surveillance & intervention."""
    if dw is None or not dw.enabled:
        return ""

    if dw.tier == 0:
        base = (
            "【斗二暗线 · 神界注视（当前阶段：静观其变）】\n"
            "海神兼修罗神唐三在神界定期俯瞰斗罗大陆以维护其「万年大计」。目前下界尚在可控范围内，无需强行出手；"
            "仅在涉及黄金树、海神阁、王冬儿神识封印或气运剧变时保持这份高高在上的暗线伏笔即可。"
        )
    elif dw.tier == 1:
        base = (
            f"【斗二暗线 · 神界注视（偏离度 {dw.deviation_score}/100 · {dw.tier_label}）】\n"
            "唐三在神界已隐约察觉下界出现计划外的变数，开始通过海神阁黄金树微弱托梦、王冬儿体内神识印记悸动等方式暗中试探。\n"
            f"- 当前神界隐形指令：{dw.narrator_directive or '安排史莱克/唐门外围人物试探主角来历与意图，切忌直接点破神界存在。'}"
        )
    elif dw.tier == 2:
        agents = "、".join(dw.active_agents) if dw.active_agents else "海神阁宿老、唐门旧部、昊天宗"
        base = (
            f"【斗二暗线 · 神界干预（偏离度 {dw.deviation_score}/100 · {dw.tier_label}）】\n"
            f"下界格局已显著偏离唐三万年大计！受限于神界不得直接插手下界的表面规矩，唐三正暗中操控下界代理人（{agents}）设局纠偏——"
            "例如借海神阁名义施压、安排王冬儿/气运之子远离主角、制造巧合磨难或诱导强敌针对主角。\n"
            f"- 当前干预指令：{dw.narrator_directive or '让下界代理人以看似合乎常理的借口介入干扰主角计划。'}"
        )
    elif dw.tier == 3:
        base = (
            f"【斗二暗线 · 神谕压制（偏离度 {dw.deviation_score}/100 · {dw.tier_label}）】\n"
            "万年大计濒临失控！唐三震怒之下不再局限于温和试探，已暗中降下海神/修罗神隐秘神谕，调动史莱克核心战力、截断主角关键机缘，并在局部法则与气运上隐蔽施压！\n"
            f"- 当前干预指令：{dw.narrator_directive or '通过神谕托梦与气运倾斜制造高张力截杀或重大变故。'}"
        )
    else:
        base = (
            f"【斗二暗线 · 撕破脸皮亲自下场（偏离度 {dw.deviation_score}/100 · {dw.tier_label}）】\n"
            "万年大计彻底崩盘！唐三已顾不得神界铁律的体面，随时可能撕破脸皮以海神神念投影、修罗杀气跨界降威、甚至借海神三叉戟/分身投影亲自下场干涉与镇压！\n"
            f"- 当前干预指令：{dw.narrator_directive or '在关键高潮节点降下令人窒息的蓝金神念威压或神界投影直接介入！'}"
        )

    return "\n".join([base, *(notes or [])])


async def consolidate_divine_watch_logs(
    save_id: int,
    *,
    force: bool = False,
    job_id: int | None = None,
) -> DivineWatchState | None:
    """
    Periodically (or manually) merge redundant older Divine Watch observations into
    a concise stage digest so the panel stays crisp and non-repetitive.
    """
    with db_session() as conn:
        expected = revision(conn, save_id)
        save_row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
        if save_row is None or str(save_row["era"]) != "douluo_2":
            return None
        dw = load_divine_watch_state(conn, save_row)
        if dw is None or not dw.enabled:
            return dw

    raw_logs = [lg for lg in dw.logs if not lg.is_consolidated]
    digests = [lg for lg in dw.logs if lg.is_consolidated]

    if not force:
        if len(raw_logs) < RAW_LOG_CONSOLIDATE_THRESHOLD and len(dw.logs) <= MAX_DIVINE_WATCH_LOGS:
            return dw
        # Keep the newest turn(s) intact without splitting logs from the same turn across groups
        newest_turn = raw_logs[0].turn if raw_logs else 0
        keep_raw: list[DivineWatchLogItem] = []
        to_merge: list[DivineWatchLogItem] = []
        for lg in raw_logs:
            if len(keep_raw) < 2 and (not keep_raw or lg.turn == newest_turn or len(keep_raw) == 1):
                if len(keep_raw) == 1 and lg.turn != newest_turn and len(raw_logs) - len(keep_raw) < 2:
                    to_merge.append(lg)
                else:
                    keep_raw.append(lg)
            elif keep_raw and lg.turn == keep_raw[-1].turn:
                # Same turn as the last kept log -> merge duplicate same-turn entry instead of splitting
                to_merge.append(lg)
            else:
                to_merge.append(lg)
        if len(digests) >= 2:
            to_merge = [*to_merge, *digests[1:]]
            keep_digests = digests[:1]
        else:
            keep_digests = digests
    else:
        if len(dw.logs) < 2:
            return dw
        # Manual consolidation: merge ALL current logs into 1 clean, unified stage digest
        keep_raw = []
        to_merge = list(dw.logs)
        keep_digests = []

    if len(to_merge) < 2:
        return dw

    all_turns: list[int] = []
    for lg in to_merge:
        if lg.turn > 0:
            all_turns.append(lg.turn)
        if lg.turn_range:
            for num in re.findall(r"\d+", lg.turn_range):
                val = int(num)
                if val > 0:
                    all_turns.append(val)
    min_t = min(all_turns) if all_turns else 0
    max_t = max(all_turns) if all_turns else dw.last_check_turn
    turn_range = f"#{min_t}–#{max_t}" if min_t and max_t and min_t != max_t else f"#{max_t}"
    sum_delta = sum(lg.deviation_delta for lg in to_merge)
    latest_date = next((lg.date for lg in to_merge if lg.date), dw.last_check_date)
    latest_tier_label = to_merge[0].tier_label or dw.tier_label
    any_revealed = any(lg.revealed for lg in to_merge)

    system_prompt = (
        "你是《斗罗大陆II》「神界注视」密录归档整理员。\n"
        "请将多条零散或重复的唐三神界巡视记录彻底去重，改写整合为 **1 条流畅、完整、不重复的阶段总览密录**。\n"
        "要求：\n"
        "1. 严禁机械拼接原句！必须重新提炼成通顺完整的话，保留核心偏离事件、唐三最新态度与当前实质干预手段；\n"
        "2. 每段必须以完整句号收尾，绝不可截断；\n"
        "3. 只输出严格合法 JSON：\n"
        "{\n"
        '  "tang_san_thought": "70-130字，提炼后的神界阶段复盘与算计（完整句子）",\n'
        '  "intervention_action": "35-85字，提炼后的当前实质干预动作（完整句子）",\n'
        '  "player_omen": "25-55字，提炼后的下界异兆总述（绝不直接暴露唐三之名，完整句子）"\n'
        "}"
    )
    user_prompt = json.dumps(
        {
            "turn_range": turn_range,
            "current_deviation_score": dw.deviation_score,
            "tier_label": latest_tier_label,
            "entries_to_consolidate": [
                {
                    "turn": lg.turn,
                    "turn_range": lg.turn_range,
                    "date": lg.date,
                    "delta": lg.deviation_delta,
                    "thought": lg.tang_san_thought,
                    "action": lg.intervention_action,
                    "omen": lg.player_omen,
                }
                for lg in to_merge
            ],
        },
        ensure_ascii=False,
    )

    merged_thought = ""
    merged_action = ""
    merged_omen = ""
    last_err: Exception | None = None
    for role in ("world_director", "state_clerk"):
        try:
            raw = await chat_completion(
                role,
                [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.3,
            )
            parsed = extract_and_clean_json(raw)
            if not isinstance(parsed, dict):
                raise ValueError("consolidation output not dict")
            t_txt = str(parsed.get("tang_san_thought") or "").strip()
            a_txt = str(parsed.get("intervention_action") or "").strip()
            o_txt = str(parsed.get("player_omen") or "").strip()
            if not t_txt:
                raise ValueError("empty consolidated thought")
            merged_thought = t_txt
            merged_action = a_txt or to_merge[0].intervention_action
            merged_omen = o_txt or to_merge[0].player_omen
            break
        except Exception as exc:
            last_err = exc
            continue

    if not merged_thought:
        logger.warning("Divine watch consolidation LLM failed (%s); using clean sentence fallback.", last_err)
        # Clean deterministic fallback: keep newest complete text without mid-sentence slicing or "。；" artifacts
        def _clean_merge_field(texts: list[str]) -> str:
            cleaned = [t.strip() for t in texts if t and t.strip()]
            if not cleaned:
                return ""
            # Prefer the newest complete entry; only add a genuinely distinct older entry if overlap is low
            primary = cleaned[0]
            extra = next(
                (t for t in cleaned[1:] if _text_overlap_ratio(t, primary) < 0.35),
                "",
            )
            if not extra:
                return primary
            sep = "" if primary.endswith(("。", "！", "？")) else "。"
            return f"{primary}{sep}{extra}"

        merged_thought = _clean_merge_field([lg.tang_san_thought for lg in to_merge])
        merged_action = _clean_merge_field([lg.intervention_action for lg in to_merge])
        merged_omen = to_merge[0].player_omen

    digest = DivineWatchLogItem(
        id=f"dw_digest_{min_t}_{max_t}_{abs(hash(merged_thought[:24])) % 100000}",
        date=latest_date,
        turn=max_t,
        turn_range=turn_range,
        is_consolidated=True,
        deviation_delta=sum_delta,
        tier_label=latest_tier_label,
        tang_san_thought=merged_thought,
        intervention_action=merged_action,
        player_omen=merged_omen,
        revealed=any_revealed,
    )

    final_logs = [*keep_raw, digest, *keep_digests][:MAX_DIVINE_WATCH_LOGS]
    updated = dw.model_copy(update={"logs": final_logs})
    with db_session() as conn:
        begin_checked(conn, save_id, expected)
        settlement_jobs.guard(conn, save_id, job_id, "snapshot")
        conn.execute(
            "UPDATE saves SET divine_watch_json = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (updated.model_dump_json(), save_id),
        )
        if job_id is not None:
            conn.execute("UPDATE settlement_jobs SET expected=? WHERE save_id=? AND message_id=?",
                         (revision(conn, save_id), save_id, job_id))
    return updated


async def evaluate_divine_watch(
    save_id: int,
    *,
    trigger_reason: str = "periodic",
    recent_summary: str = "",
    job_id: int | None = None,
) -> DivineWatchState | None:
    """Periodic Douluo 2 God Realm evaluation by Tang San (with anti-repetition & auto-consolidation)."""
    with db_session() as conn:
        expected = revision(conn, save_id)
        save_row = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
        if save_row is None or str(save_row["era"]) != "douluo_2":
            return None
        dw = load_divine_watch_state(conn, save_row)
        if dw is None or not dw.enabled:
            return dw

        current_date = str(save_row["current_date"] or "")
        current_turn = int(save_row["current_turn"] or 0)
        enabled_mods_raw = save_row["enabled_mods_json"] if "enabled_mods_json" in save_row.keys() else "[]"
        try:
            enabled_mods = json.loads(enabled_mods_raw or "[]")
        except json.JSONDecodeError:
            enabled_mods = []

        char_row = conn.execute("SELECT name, mod_states_json FROM characters WHERE save_id = ?", (save_id,)).fetchone()
        protagonist_name = str(char_row["name"]) if char_row else "主角"
        try:
            mod_states = json.loads(char_row["mod_states_json"] or "{}") if char_row else {}
        except json.JSONDecodeError:
            mod_states = {}

        bf_rows = conn.execute(
            "SELECT cause, world_truth FROM butterfly_logs WHERE save_id = ? ORDER BY id DESC LIMIT 8",
            (save_id,),
        ).fetchall()
        mem_rows = agent_memories(conn, save_id, "divine",
                                  recent_summary[:400] + " 霍雨浩 王冬儿 唐舞桐 气运 神界 神考 史莱克")
        npc_rows = conn.execute(
            "SELECT name, relationship, affinity, life_status, notes FROM npcs WHERE save_id = ? ORDER BY affinity DESC LIMIT 12",
            (save_id,),
        ).fetchall()

    ctx = divine_context(enabled_mods, mod_states)
    has_truesight = ctx.shield

    previous_observations = [
        {
            "turn": lg.turn,
            "turn_range": lg.turn_range,
            "is_consolidated": lg.is_consolidated,
            "delta": lg.deviation_delta,
            "thought": lg.tang_san_thought[:140],
            "action": lg.intervention_action[:90],
        }
        for lg in dw.logs[:4]
    ]

    system_prompt = (
        "你是《斗罗大陆II：绝世唐门》神界执法者「海神兼修罗神·唐三」的后台推演模块。\n"
        "你正立于神界委员会云端，定期俯瞰斗罗星下界，审视自己的「万年大计」（掌控气运之子霍雨浩、安排女儿唐舞桐/王冬儿的命运、维持唐门与史莱克绝对主导、收割斗罗星位面气运）是否偏离轨道。\n"
        "【反复读铁律（极重要）】\n"
        "- 请先阅读 `previous_observations` 中唐三此前已经记录过的巡视密录！\n"
        "- **严禁重复表述此前已经说过的担忧或干预动作**；只聚焦于 `last_check_turn` 之后下界新出现的变化、新人物互动或新蝴蝶分歧。\n"
        "- 若上次巡视之后下界仅是常规赶路/日常过渡、没有任何新的实质性偏离或变故（且非玩家手动点检），请设 `\"skip_log\": true` 与 `\"deviation_delta\": 0`，不要强行凑一条重复密录。\n"
        "输出严格 JSON：\n"
        "{\n"
        '  "skip_log": false,\n'
        '  "deviation_delta": 0,\n'
        '  "active_agents": ["海神阁黄金树托梦", "王冬儿神识印记"],\n'
        '  "tang_san_thought": "仅针对本次新变化的唐三内心盘算（55-110字，切忌复读旧条目）",\n'
        '  "intervention_action": "本次新增或调整的具体干预动作",\n'
        '  "player_omen": "下界主角隐约察觉到的细微异象或直觉（25-55字，绝不直接暴露唐三之名）",\n'
        '  "narrator_directive": "给叙事作家的下回合隐形安排指令（若无需立刻介入可留空）"\n'
        "}\n"
        "注：`deviation_delta` 范围 -10 至 +25（普通日常偏离 0~+4，抢夺气运机缘/改变霍雨浩(瞳)或王冬儿命运 +10~+22；若主角拥有真神残响屏蔽视线，增长幅度减半）。"
    )

    user_prompt = json.dumps(
        {
            "current_date": current_date,
            "current_turn": current_turn,
            "last_check_turn": dw.last_check_turn,
            "trigger_reason": trigger_reason,
            "current_deviation_score": dw.deviation_score,
            "current_tier": dw.tier_label,
            "previous_observations": previous_observations,
            "protagonist": protagonist_name,
            "recent_summary": recent_summary[:400],
            "butterflies": [dict(r) for r in bf_rows],
            "recent_memories": [dict(r) for r in mem_rows],
            "key_npcs": [dict(r) for r in npc_rows],
            **ctx.facts,
            "protagonist_has_truesight_shield": has_truesight,
        },
        ensure_ascii=False,
    )

    skip_log = False
    try:
        raw = await chat_completion(
            "world_director",
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.5,
        )
        data = extract_and_clean_json(raw)
        if not isinstance(data, dict):
            raise ValueError("divine watch output not dict")
        skip_log = bool(data.get("skip_log", False)) and trigger_reason != "manual"
        delta = max(-10, min(25, int(data.get("deviation_delta") or 0)))
        if has_truesight and delta > 0:
            delta = max(1, delta // 2)
        next_score = max(0, min(100, dw.deviation_score + delta))
        next_tier, next_label = _tier_from_score(next_score)
        agents = [str(a).strip() for a in (data.get("active_agents") or []) if str(a).strip()][:6]
        thought = str(data.get("tang_san_thought") or "").strip()
        action = str(data.get("intervention_action") or "").strip()
        omen = str(data.get("player_omen") or "").strip()
        directive = str(data.get("narrator_directive") or "").strip()
    except Exception:
        bf_bonus = min(14, len(bf_rows) * 4)
        base_delta = 12 if trigger_reason == "major_intervention" else (4 if bf_rows else 2)
        delta = base_delta + (bf_bonus // 2)
        if has_truesight:
            delta = max(1, delta // 2)
        next_score = max(0, min(100, dw.deviation_score + delta))
        next_tier, next_label = _tier_from_score(next_score)
        agents = (
            ["海神阁黄金树", "王冬儿神识印记"]
            if next_tier <= 1
            else ["海神阁宿老", "昊天宗双老", "唐门旧部"]
            if next_tier == 2
            else ["海神暗谕", "海神阁核心", "气运压制"]
            if next_tier == 3
            else ["海神神念投影", "修罗杀意降威"]
        )
        thought = (
            f"下界近日出现名为「{protagonist_name}」的异数，气运流向已偏离万年大计预估（偏离度 {next_score}%）。"
            + ("此子似乎带有奇异屏蔽，视线竟略微受阻……" if has_truesight else "决不能容许斗罗星与气运之子脱离掌控。")
        )
        action = {
            0: "暂不惊动下界，继续于神界云端例行监视。",
            1: "微调黄金树共鸣，令史莱克暗中留意此人底细。",
            2: "借托梦与神识微引，推动下界代理人（海神阁宿老/唐门）出面试探与牵制。",
            3: "暗降隐秘海神神谕，布局截断主角后续机缘并施压关键人物。",
            4: "彻底撕破神界规矩的伪装，凝聚一缕海神神念投影准备亲自下场抹除变数！",
        }[next_tier]
        omen = (
            "你仰望苍穹时，真神残响忽地泛起一丝清冷警兆——仿佛极高天外有一道傲慢伪神的视线短暂掠过，却被你的星辉余韵悄然折散。"
            if has_truesight
            else "刹那间微风莫名一滞，心头掠过一丝难以言喻的被俯视寒意，抬头望去却只见万里晴空。"
        )
        directive = action

    # Guard against near-duplicate periodic logs
    if not skip_log and trigger_reason != "manual" and dw.logs:
        latest_prev = dw.logs[0]
        if (
            abs(delta) <= 2
            and _text_overlap_ratio(thought, latest_prev.tang_san_thought) >= 0.72
            and _text_overlap_ratio(action, latest_prev.intervention_action) >= 0.72
        ):
            skip_log = True

    if skip_log:
        updated_logs = list(dw.logs)
        next_score = dw.deviation_score
        next_tier = dw.tier
        next_label = dw.tier_label
    else:
        new_log = DivineWatchLogItem(
            id=f"dw_{current_turn}_{abs(hash(f'{current_date}_{next_score}_{thought[:20]}')) % 100000}",
            date=current_date,
            turn=current_turn,
            deviation_delta=delta,
            tier_label=next_label,
            tang_san_thought=thought,
            intervention_action=action,
            player_omen=omen,
            revealed=False,
        )
        updated_logs = [new_log, *dw.logs][:15]

    updated = DivineWatchState(
        enabled=dw.enabled,
        deviation_score=next_score,
        tier=next_tier,
        tier_label=next_label,
        active_agents=agents or dw.active_agents,
        last_check_date=current_date,
        last_check_turn=current_turn,
        narrator_directive=directive or dw.narrator_directive,
        shielded_by_truesight=has_truesight,
        logs=updated_logs,
    )

    with db_session() as conn:
        begin_checked(conn, save_id, expected)
        settlement_jobs.guard(conn, save_id, job_id, "snapshot")
        conn.execute(
            "UPDATE saves SET divine_watch_json = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (updated.model_dump_json(), save_id),
        )
        if job_id is not None:
            conn.execute("UPDATE settlement_jobs SET expected=? WHERE save_id=? AND message_id=?",
                         (revision(conn, save_id), save_id, job_id))

    # Auto-consolidate when raw logs pile up
    raw_count = sum(1 for lg in updated.logs if not lg.is_consolidated)
    if raw_count >= RAW_LOG_CONSOLIDATE_THRESHOLD or len(updated.logs) > MAX_DIVINE_WATCH_LOGS:
        consolidated = await consolidate_divine_watch_logs(save_id, force=False, job_id=job_id)
        if consolidated is not None:
            return consolidated

    return updated

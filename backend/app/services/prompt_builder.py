from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from app.mods.registry import divine_context
from app.mods.registry import collect_prompt_injections
from app.services.save_state import load_save_full_state
from app.schemas.character import CharacterCreatePayload
from app.schemas.preset import PresetPromptItem, PresetSamplingParams
from app.schemas.world import (
    PromptLayerItem,
    PromptPreviewResponse,
    TriggeredWorldbookMeta,
)
from app.services.divine_watch_service import (
    build_divine_watch_prompt_block,
    load_divine_watch_state,
)
from app.services.llm_router import get_context_params, reserve_output
from app.services.events import event_info
from app.services.context_recall import message_cost, recall, recent_turns, setting
from app.services.preset_parser import render_preset_text
from app.services.style_presets import get_pov_instruction, get_writing_style_prompt
from app.services.turn_pipeline import (
    get_naming_guide_prompt_block,
    should_inject_naming_guide,
    summarize_character_for_prompt,
)
from app.services.npc_mind import read_mind, mindset_for_prompt
from app.services.world_simulator import get_nearby_timeline_window
from app.services.worldbook_engine import estimate_tokens, retrieve_worldbook_for_prompt


@dataclass
class AssembledPromptResult:
    messages: list[dict[str, str]]
    sampling_params: dict[str, Any]
    preview: PromptPreviewResponse


def _load_active_preset(
    conn: sqlite3.Connection,
    active_preset_id: int | None,
) -> tuple[str | None, PresetSamplingParams, list[PresetPromptItem]]:
    row = None
    if active_preset_id is not None:
        row = conn.execute("SELECT * FROM presets WHERE id = ?", (active_preset_id,)).fetchone()
    if row is None:
        row = conn.execute(
            "SELECT * FROM presets WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
        ).fetchone()
    if row is None:
        return None, PresetSamplingParams(), []

    try:
        sampling = PresetSamplingParams.model_validate(json.loads(row["sampling_params_json"] or "{}"))
    except Exception:
        sampling = PresetSamplingParams()

    try:
        raw_prompts = json.loads(row["prompts_json"] or "[]")
        prompts = [PresetPromptItem.model_validate(p) for p in raw_prompts if isinstance(p, dict)]
    except Exception:
        prompts = []

    return str(row["name"]), sampling, prompts


WORD_COUNT_PRESETS: dict[str, tuple[str, int, int]] = {
    "compact": ("紧凑精炼", 500, 800),
    "standard": ("标准详实", 1000, 1600),
    "rich": ("沉浸细腻", 1800, 2800),
    "epic": ("史诗长章", 3000, 4500),
}

COT_DEPTH_PRESETS: dict[str, tuple[str, int, int]] = {
    "compact": ("精简自检", 240, 420),
    "deep": ("深度推演", 700, 1200),
    "ultra": ("极致推演", 1300, 2100),
}


def build_turn_check_instruction(
    cot_depth: str,
    *,
    pov_label: str,
    wc_min: int,
    wc_max: int,
    mod_turn_check_items: list[str],
) -> str:
    depth_key = cot_depth if cot_depth in COT_DEPTH_PRESETS else "deep"
    label, cot_min, cot_max = COT_DEPTH_PRESETS[depth_key]

    if depth_key == "compact":
        extra_turn_checks = ""
        if mod_turn_check_items:
            extra_turn_checks = "\n" + "\n".join(
                f"   ({5 + idx}) {item}" for idx, item in enumerate(mod_turn_check_items)
            )
        return (
            f"3. 在输出正文之前，你必须先在隐藏标签 <turn_check>...</turn_check> 内完成【{label}】（控制在 {cot_min}–{cot_max} 字内）：\n"
            "   (1) 行为可行性：核对玩家行动是否受当前剩余魂力（按环位绝对扣点，严禁无视耗蓝或透支强开大招）/物品/物理距离限制；\n"
            "   (2) 多方信息迷雾：分别列出「主角已知」「在场 NPC 已知与未知」「NPC 基于片面信息的合理猜测」，严禁 NPC 开天眼；\n"
            "   (3) NPC 人格、实时所在地点与战力层级锚定；\n"
            f"   (4) 叙事人称（当前锁定：{pov_label}）、斗罗历年份、时代与天象设定检查（严防跨时代穿帮，斗罗大陆天穹仅有一轮明月）。"
            f"{extra_turn_checks}"
        )

    mod_redlines = ""
    if mod_turn_check_items:
        mod_redlines = "\n" + "\n".join(f"     · {item}" for item in mod_turn_check_items)

    ultra_extra = ""
    if depth_key == "ultra":
        ultra_extra = (
            "\n   - 【极致推演附加要求】：把篇幅全部投入到高价值推演——深化 Step 2 的多方误判与信息错位张力，"
            "在 Step 3 展开在场人物的潜台词心理博弈，在 Step 4 给出分段场景分镜、环境光影伏笔、对话拉扯层次及战斗逐招拆解（严禁靠重抄 L3/L4 面板凑字数）。"
        )

    return (
        f"3. 在输出正文之前，你必须先在隐藏标签 <turn_check>...</turn_check> 内完成高密度四步【{label}】（总字数控制在 **{cot_min}–{cot_max} 字**；后台已维护时间账本、世界书与数值结算，**严禁重抄 L3 世界书、L4 角色面板或未出场人物清单**，把全部思考聚焦在剧情推演与防穿帮上；务必严格闭合 </turn_check> 后再写正文）：\n"
        "   请严格按以下 4 步结构与标题格式推演（每步之间用 `---` 分隔）：\n"
        "   ---\n"
        "   [step 1·行为闸门与触发点]\n"
        "   - 行动拆解与可行性闸门：明确玩家本轮意图，只核对硬约束——是否受剩余魂力（按环位绝对扣点，严禁透支强开大招）、物品、距离耗时或已启用 MOD 资源边界限制。\n"
        "   - 触发点与局势衔接：预判本轮行动会触动主角哪一核心性格特质；仅在本轮踩中原著时间线节点、L1 既定真相（HEM）或幕后导演指令时简要注明衔接方式（普通日常不复读日期与历史）。\n"
        "   ---\n"
        "   [step 2·多方信息迷雾与误判推演]\n"
        "   - 信息差拆解：分别列出「主角已知与未知」「在场各 NPC 各自已知与未知」，严格隔离后台隐秘真相与主角未觉醒/未识破的秘密。\n"
        "   - NPC 合理误判：推演在场 NPC 基于有限视野与片面线索会脑补出什么合情合理的猜测或误判，严禁任何 NPC 开天眼。\n"
        "   ---\n"
        "   [step 3·在场NPC反应锚定与博弈]\n"
        "   - 只写本轮实际出场交互的 NPC：锚定其当下情绪、说话口吻、对主角的称呼、伪装/知情边界与实力地位差，直接推演面对玩家本轮言行时 TA 会如何接招、试探、配合或反击（杜绝 OOC）。\n"
        "   ---\n"
        "   [step 4·场景碰撞、演出与红线快检]\n"
        "   - 场景演出规划：按时间线编排本轮起承转合、动作神态细节、对话交锋、具体招式或法术咒文演出；若有战斗则推演攻防交互、消耗与胜负边界（无战斗略过）；明确结尾自然留出的玩家行动钩子（严禁替玩家越权做决定或说长段未声明台词）。\n"
        "   - 红线快检（2–4 行直击易错点）：\n"
        f"     · 锁定人称「{pov_label}」、目标正文约 {wc_min}–{wc_max} 字、无游戏系统术语/JSON；\n"
        "     · 时代与天象边界：严防跨时代穿帮，斗罗大陆天穹只有唯一一轮明月（严禁双月）；"
        f"{mod_redlines}"
        f"{ultra_extra}"
    )


def resolve_word_count_guidance(
    preset: str,
    custom_min: int = 1200,
    custom_max: int = 2000,
) -> tuple[str, int, int]:
    if preset == "custom":
        lo = max(200, min(10000, int(custom_min or 1200)))
        hi = max(lo + 100, min(12000, int(custom_max or 2000)))
        return "自定义", lo, hi
    return WORD_COUNT_PRESETS.get(preset, WORD_COUNT_PRESETS["standard"])


def build_six_layer_prompt(
    conn: sqlite3.Connection,
    *,
    save_id: int,
    user_text: str,
    history_limit: int | None = None,
    worldbook_token_budget: int | None = None,
    ooc_directive: str = "",
) -> AssembledPromptResult:
    """
    Assemble the complete M3 Six-Layer Prompt Pipeline (L1 - L6) for Narrator:
      L1: System DM Rules, <turn_check> Fog-of-War Protocol, Word Count, Critique Overrides, World Truths
      L2: Active SillyTavern Preset (filtered & ordered, {{user}} substituted)
      L3: Three-Layer Douluo Worldbook (universe + era + dynamic triggered by recent 3 turns & scene)
      L4: Protagonist Long Lore, Dual-Track Status Snapshot, Environment, Known NPCs, Director Cue
      L5: Relevant events and complete recent turns, excluding facts already fixed in L1.
      L6: Current Player Action Input
    """
    params = get_context_params()
    cfg_hist_limit = 2 * setting(params, "history_turns", 12, 2, 60)
    cfg_wb_budget = setting(params, "worldbook_token_budget", 3800, 400, 20000)
    effective_history_limit = cfg_hist_limit if history_limit is None else history_limit
    effective_wb_budget = cfg_wb_budget if worldbook_token_budget is None else worldbook_token_budget

    full_state = load_save_full_state(conn, save_id)
    save = full_state.save
    char_payload = CharacterCreatePayload.model_validate(
        full_state.character.model_dump(exclude={"id", "save_id"})
    )

    # Fetch recent messages (configured history_turns * 2)
    history_rows = (
        conn.execute(
            """
            SELECT turn_index, role, content
            FROM messages
            WHERE save_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (save_id, effective_history_limit),
        ).fetchall()
        if effective_history_limit > 0
        else []
    )
    turns = recent_turns(history_rows)
    history = [m for group in reversed(turns[:3]) for m in group]

    # Legacy HEMs stay fixed. New events and optional facts compete for the recall budget.
    mem_rows = conn.execute(
        """
        SELECT id, source_json, event_json, memory_type, start_turn, end_turn, event_date, location, summary_text
        FROM memory_summaries
        WHERE save_id = ?
        ORDER BY id ASC
        """,
        (save_id,),
    ).fetchall()

    hem_texts: set[str] = set()
    optional_texts: set[str] = set()
    hems: list[str] = []
    ltm_count = stm_count = optional_facts = 0
    for r in mem_rows:
        mtype = (r["memory_type"] or "LTM").upper()
        if mtype == "HEM":
            info = event_info(r)
            if not info.always:
                optional_facts += 1
                optional_texts.add(r["summary_text"].strip())
                continue
            prefix = " ".join(x for x in (r["event_date"], r["location"]) if x).strip()
            line = f"{prefix}：{r['summary_text']}".strip(" ：")
            key = r["summary_text"].strip()
            if key not in hem_texts:
                if info.known_by:
                    line += "（仅知情：" + "、".join(info.known_by) + "）"
                hems.append(line)
                hem_texts.add(key)
        elif mtype == "STM":
            stm_count += 1
        else:
            ltm_count += 1

    # Fetch M5 butterfly_logs world_truth (if any exist)
    butterfly_rows = conn.execute(
        "SELECT world_truth FROM butterfly_logs WHERE save_id = ? ORDER BY id ASC",
        (save_id,),
    ).fetchall()
    world_truths = list(dict.fromkeys(
        r["world_truth"].strip() for r in butterfly_rows
        if r["world_truth"].strip() and r["world_truth"].strip() not in hem_texts and r["world_truth"].strip() not in optional_texts
    ))

    # Fetch M5 director cue (if any exists)
    director_row = conn.execute(
        "SELECT last_director_cue, current_arc_title FROM director_outlines WHERE save_id = ?",
        (save_id,),
    ).fetchone()
    director_cue = ""
    if director_row and save.director_intensity != "sandbox":
        director_cue = str(director_row["last_director_cue"]).strip()

    # Scan recent 3 turns (~6 messages) + current user_text + location + scene_summary
    recent_msgs_text = "\n".join(m["content"] for m in history[-6:])
    scan_blob = "\n".join(
        x
        for x in (
            save.current_location,
            save.scene_summary,
            recent_msgs_text,
            user_text,
        )
        if x
    )

    # Collect pluggable MOD prompt injections across L1 / <turn_check> / L3 / L4
    mod_injection = collect_prompt_injections(
        save.enabled_mods,
        char_payload,
        char_payload.mod_states,
        {
            "era": save.era,
            "current_date": save.current_date,
            "time_of_day": save.time_of_day,
            "season": save.season,
            "weather": save.weather,
            "current_location": save.current_location,
            "user_text": user_text,
            "scan_text": scan_blob,
            "known_npc_names": [n.name for n in full_state.npcs if n.known_by_player],
        },
    )

    # ---------------- L1: System Rules + POV + <turn_check> + World Truth Overrides ----------------
    pov_label, pov_rule = get_pov_instruction(
        save.narrative_pov,
        char_payload.name,
        char_payload.profile.gender,
    )
    wc_label, wc_min, wc_max = resolve_word_count_guidance(
        save.target_word_count,
        save.custom_word_min,
        save.custom_word_max,
    )
    cot_depth = save.cot_depth if save.cot_depth in COT_DEPTH_PRESETS else "deep"
    turn_check_block = build_turn_check_instruction(
        cot_depth,
        pov_label=pov_label,
        wc_min=wc_min,
        wc_max=wc_max,
        mod_turn_check_items=mod_injection.turn_check_items,
    )
    l1_parts = [
        "你是《斗罗大陆》像素风 AI 跑团游戏的地下城主（DM）兼叙事作家。",
        "【核心铁律】\n"
        "1. 严禁替玩家角色做决定、替玩家说出对话或擅自推进玩家未声明的行动；每次正文结尾自然留出行动空间。\n"
        "2. 严禁在正文末尾输出 JSON、状态栏代码或重抄角色属性面板。\n"
        f"{turn_check_block}\n"
        f"4. 【叙事人称锁定：{pov_label}】{pov_rule}\n"
        f"5. 【正文字数与展开要求（{wc_label}）】关闭 </turn_check> 后，正文字数请充实饱满地控制在约 **{wc_min}–{wc_max} 字**之间：充分展开环境光影、动作细节、人物神态与对话交锋，切忌草草几句敷衍收尾。",
    ]
    if save.pending_critique_directive.strip():
        l1_parts.append(
            "【最高优先级 · 玩家评价纠偏指令（本回合务必严格落实修正）】\n"
            + save.pending_critique_directive.strip()
        )
    if mod_injection.l1_rules:
        l1_parts.extend(mod_injection.l1_rules)
    if world_truths or hems:
        truth_lines = [f"- {t}" for t in world_truths] + [f"- [永久世界线变动] {h}" for h in hems]
        l1_parts.append(
            "【最高优先级：不可违背的既定世界真相（强覆盖原著记忆）】\n" + "\n".join(truth_lines)
        )
    l1_text = "\n\n".join(l1_parts)

    # ---------------- L2: Built-in Writing Style + Active SillyTavern Preset ----------------
    style_name, style_block = get_writing_style_prompt(save.writing_style, save.writing_style_custom)
    preset_name, sampling_model, preset_prompts = _load_active_preset(conn, save.active_preset_id)
    st_preset_text = render_preset_text(preset_prompts, char_payload.name) if preset_prompts else ""
    l2_parts = [x for x in (style_block, st_preset_text) if x]
    l2_text = "\n\n".join(l2_parts)
    sampling_dict = {
        k: v
        for k, v in sampling_model.model_dump().items()
        if v is not None
    }

    # ---------------- L4: Protagonist Card + Live Snapshot + Nearby Canon Minor Events + NPCs + Director Cue ----------------
    nearby_minors, upcoming_majors = get_nearby_timeline_window(
        conn,
        save_id=save_id,
        era=save.era,
        current_date=save.current_date,
        minor_limit=4,
        major_limit=2,
    )
    timeline_lines: list[str] = []
    if nearby_minors:
        for mev in nearby_minors:
            if mev.dependency_state != "ready":
                timeline_lines.append(f"- {mev.title}（{mev.dependency_reason}，不可照搬原作结果）")
                continue
            actors = "、".join(mev.key_actors[:4])
            timeline_lines.append(
                f"- [小事件·{mev.scheduled_time} @ {mev.location}] {mev.title}"
                + (f"（关键人物:{actors}）" if actors else "")
                + f"：{mev.canon_outcome}"
            )
    if upcoming_majors:
        for maj in upcoming_majors:
            if maj.dependency_state != "ready":
                timeline_lines.append(f"- {maj.title}（{maj.dependency_reason}，不可照搬原作结果）")
                continue
            timeline_lines.append(
                f"- [近期大节点·{maj.scheduled_time} @ {maj.location or '大陆舞台'}] {maj.title}：{maj.canon_outcome[:90]}"
            )
    timeline_block = "\n".join(timeline_lines)

    l4_parts = [
        f"【当前世界与场景】\n"
        f"时代：{save.era} | 时间：{save.current_date} {save.season} {save.time_of_day} | "
        f"天气：{save.weather} | 地点：{save.current_location or '未知'}"
        + (f"\n场景简述：{save.scene_summary}" if save.scene_summary else ""),
        f"【主角实时状态】\n{summarize_character_for_prompt(char_payload, save.enabled_mods)}",
    ]
    if mod_injection.l4_status:
        l4_parts.extend(mod_injection.l4_status)
    if char_payload.long_lore.strip():
        l4_parts.append(f"【主角背景与长设定卡】\n{char_payload.long_lore.strip()[:2600]}")
    if timeline_block:
        l4_parts.append(
            "【当前年份附近原著大小事件参考（防断档与防编造：若主角未干扰则按此脉络自然发展；若与 L1 既定世界真相/HEM 冲突则绝对服从 L1，且严禁在未到时间或主角不知情时剧透）】\n"
            + timeline_block
        )
    if director_cue:
        l4_parts.append(f"【幕后导演隐形节奏指令（仅控制叙事节奏，勿向玩家泄露）】\n{director_cue}")

    # Douluo 2 Tang San God Realm Surveillance & Intervention block (with cross-MOD hooks)
    if save.era == "douluo_2" and save.divine_watch_enabled:
        save_row_dw = conn.execute("SELECT * FROM saves WHERE id = ?", (save_id,)).fetchone()
        if save_row_dw is not None:
            dw_state = load_divine_watch_state(conn, save_row_dw)
            ctx = divine_context(save.enabled_mods, char_payload.mod_states)
            dw_block = build_divine_watch_prompt_block(dw_state, notes=ctx.notes)
            if dw_block:
                l4_parts.append(dw_block)

    if ooc_directive.strip():
        l4_parts.append(f"【本轮最高优先节奏/导演破局指令】\n{ooc_directive.strip()}")
    # Reserve mandatory sections, output and the latest intact exchange first.
    mod_l3 = "\n\n".join(mod_injection.l3_lore)
    reserved = reserve_output(params, sampling_dict, wc_max + COT_DEPTH_PRESETS[cot_depth][2])
    base_l4 = estimate_tokens("\n\n".join(l4_parts))
    fixed = base_l4 + sum(estimate_tokens(t) for t in (l1_text, l2_text, mod_l3, user_text.strip()))
    # Allow for separators, rounding, message envelopes and provider-specific framing.
    window = setting(params, "context_window", max(24576, fixed + reserved + 4096), 4096, 2000000)
    input_budget = max(0, window - reserved)
    available = max(0, input_budget - fixed - 96)
    turn_costs = [sum(message_cost(m) for m in group) for group in turns]
    latest = turn_costs[0] if turns and turn_costs[0] <= available else 0
    available -= latest

    tasks = [q for q in save.quests if q.status == "active"]
    tasks.sort(key=lambda q: (q.title in user_text, q.type == "main"), reverse=True)
    task_text = "\n".join(f"- {q.title[:60]}：{(q.progress or q.desc)[:100]}" for q in tasks[:6])
    from app.services.living import load as read_life
    life=read_life(conn, save_id)
    from app.services.lives import options
    if not options(life)["允许死亡"]:
        l4_parts.append("【世界规则】本档保护人物生命。遇到致命危险时改写为受伤或获救，不写人物死亡。")
    from app.services.incidents import view as pending_events
    happenings=pending_events(life,save.current_date)
    if happenings or life.get("past"):
        l4_parts.append("【世事】未决事件不可擅自跳过或裁定。"+str(happenings[:3])+str(life.get("past",[])[-2:]))
    if life.get("battle"):
        l4_parts.append("【交锋中】"+str(life["battle"])+"。战局只按程序裁定推进，掩护满三次即达成撤离目标。")
    if life.get("school"):l4_parts.append("【在读与毕业记录】"+str(life["school"]))
    if life.get("groups"):
        from app.services.society import entries
        l4_parts.append("【当地社会身份】"+str([(e["town"],e["name"],e["rank"],e["rep"]) for e in entries(life,save.current_location)]))
    recent=[e for e in life["log"] if e["kind"] in ("来信","回信","退信","约定")][-3:]
    if recent or life.get("promises"):
        l4_parts.append("【玩家已收消息与约定，仅主角知晓，作为背景资料】"+str([(e["kind"],e.get("name",""),e["text"][:100]) for e in recent])+str([(e["name"],e["status"],e["text"][:80]) for e in life.get("promises",[])[-4:]]))
    known = [n for n in full_state.npcs if n.known_by_player and n.name]
    scene = save.scene_summary + "\n" + recent_msgs_text[-1200:]
    known.sort(key=lambda n: (n.name in user_text, bool(n.current_location and n.current_location == save.current_location),
                              n.name in scene, n.is_favorite, n.name in task_text, n.id), reverse=True)
    npc_lines = []
    npc_space = min(2400, available // 4)
    if task_text:
        block = "【进行中任务】\n" + task_text
        if estimate_tokens(block) < npc_space // 2:
            l4_parts.append(block)
            npc_space -= estimate_tokens(block) + 2
    minds = {r["id"]: read_mind(r) for r in conn.execute(
        "SELECT id,mind_json FROM npcs WHERE save_id=? AND known_by_player=1 AND mind_json!='{}'", (save_id,)
    )}
    for n in known:
        details = [n.identity or "未知身份", f"关系:{n.relationship}", f"好感:{n.affinity}", f"状态:{n.life_status}"]
        for label, value in (("实力", n.power_desc), ("当前位置", n.current_location), ("人格锚点", n.personality_anchor)):
            if value:
                details.append(f"{label}:{value}")
        if n.is_favorite and n.current_activity:
            details.append(f"★正在:{n.current_activity}")
        line = f"- {n.name}（{'，'.join(details)}）"
        if n.id in minds:
            last=minds[n.id].life.get("seen",{})
            if last.get("date") and n.name in user_text:
                from app.services.world_clock import ordinal as serial_day
                gap=(serial_day(save.current_date) or 0)-(serial_day(last["date"]) or 0)
                if gap>=90:
                    line+=f" · 已阔别{gap}天，前次相遇在{last.get('place','')}，当时为{last.get('level') or '未知'}级。让对方自主决定是否透露近况。"
            personal = mindset_for_prompt(minds[n.id], user_text,options(life)["多维关系"])
            if personal:
                line += "\n  个人视角 " + personal[:480]
        cost = estimate_tokens(line) + 2
        if cost <= npc_space:
            npc_lines.append(line)
            npc_space -= cost
    if npc_lines:
        l4_parts.append("【相关已结识 NPC（★关注人物仅在主角到达其所在地点时现场互动，远方人物不得获知主角动向）】\n个人视角隔离：世界真相、前情与其他角色的认知不可共享。听闻须注明消息来源，推测不得当作事实，未知项不得表现为知晓。缺少依据时保持不知情。\n"
                        + "\n".join(npc_lines))
    l4_text = "\n\n".join(l4_parts)
    available = max(0, available - (estimate_tokens(l4_text) - base_l4))

    memory_budget = setting(params, "memory_token_budget", 2400, 0, 20000)
    effective_wb_budget = min(effective_wb_budget, available - min(available // 3, memory_budget if ltm_count or stm_count or optional_facts else 0))
    l3_text, triggered_wb = retrieve_worldbook_for_prompt(
        conn, save_id=save_id, era=save.era, scan_text=scan_blob,
        token_budget=effective_wb_budget, enabled_mods=save.enabled_mods,
    )
    if not any("武魂与魂技设计" in meta.title for meta in triggered_wb) and should_inject_naming_guide(char_payload, scan_blob):
        guide = get_naming_guide_prompt_block()
        if estimate_tokens(l3_text) + estimate_tokens(guide) + 2 <= available:
            l3_text = "\n\n".join(filter(None, (l3_text, guide)))
    available = max(0, available - estimate_tokens(l3_text))
    l3_text = "\n\n".join(filter(None, (l3_text, mod_l3)))

    memory_budget = min(memory_budget, available)
    turn_numbers = list(dict.fromkeys(row["turn_index"] for row in history_rows))

    def select_history(space: int) -> int:
        for i, cost in enumerate(turn_costs):
            if cost > space:
                return i
            space -= cost
        return len(turn_costs)

    def select_events(count: int, budget: int):
        return recall(mem_rows, action=user_text, scene=scene, location=save.current_location, tasks=task_text,
                      names=[n.name for n in known], turn=save.current_turn, budget=budget,
                      permanent=hem_texts.union(world_truths), covered=set(turn_numbers[:count]))

    # Reserve the latest exchange first. Refill any freed slots only within the original cost.
    space = available + latest
    guaranteed = select_history(space - memory_budget)
    l5_mem_text, recalled = select_events(guaranteed, memory_budget)
    spent = estimate_tokens(l5_mem_text)
    kept = select_history(space - spent)
    if kept > guaranteed and recalled:
        l5_mem_text, recalled = select_events(kept, min(memory_budget, spent))
    history = [m for group in reversed(turns[:kept]) for m in group]

    # Build final OpenAI `messages` array cleanly
    system_blocks = [l1_text]
    if l2_text:
        system_blocks.append(l2_text)
    if l3_text:
        system_blocks.append(l3_text)
    system_blocks.append(l4_text)
    if l5_mem_text:
        system_blocks.append(l5_mem_text)

    messages: list[dict[str, str]] = [
        {"role": "system", "content": "\n\n---\n\n".join(system_blocks)}
    ]
    messages.extend(history)
    if user_text.strip():
        messages.append({"role": "user", "content": user_text.strip()})

    # Build L1-L6 breakdown for Prompt Inspector
    history_preview = "\n".join(
        f"[{m['role'].upper()}] {m['content'][:180]}{'...' if len(m['content']) > 180 else ''}"
        for m in history
    )
    l5_full_for_inspector = "\n\n".join(
        x for x in (l5_mem_text, f"【近期完整对话原文（共 {len(history)} 条，不含弹幕）】\n{history_preview}" if history else "") if x
    ) or "（暂无历史记忆与对话）"
    l5_tokens = estimate_tokens(l5_mem_text) + sum(estimate_tokens(m["content"]) for m in history)

    layers = [
        PromptLayerItem(
            layer="L1",
            title="系统规则、信息迷雾协议与世界真相覆写",
            content=l1_text,
            estimated_tokens=estimate_tokens(l1_text),
            meta={"hem_overrides": len(hems), "butterfly_truths": len(world_truths), "cot_depth": cot_depth},
        ),
        PromptLayerItem(
            layer="L2",
            title=f"文风与酒馆预设层（文风:{style_name} / ST预设:{preset_name or '未启用'}）",
            content=l2_text or "（未启用内置文风与酒馆 Preset，使用系统默认叙事）",
            estimated_tokens=estimate_tokens(l2_text),
            meta={"writing_style": style_name, "preset_name": preset_name, "sampling_params": sampling_dict},
        ),
        PromptLayerItem(
            layer="L3",
            title=f"三层斗罗世界书（命中 {len(triggered_wb)} 条 / 预算 {effective_wb_budget} tok）",
            content=l3_text or "（未命中任何世界书词条）",
            estimated_tokens=estimate_tokens(l3_text),
            meta={"triggered_count": len(triggered_wb), "token_budget": effective_wb_budget},
        ),
        PromptLayerItem(
            layer="L4",
            title=f"主角长设定卡、实时状态快照（含 {len(save.enabled_mods)} 个已启用 MOD）与在场 NPC",
            content=l4_text,
            estimated_tokens=estimate_tokens(l4_text),
            meta={"npc_count": len(npc_lines), "has_director_cue": bool(director_cue), "enabled_mods": save.enabled_mods},
        ),
        PromptLayerItem(
            layer="L5",
            title=f"往事与近期对话（常驻事实 {len(hems)} / 召回 {len(recalled)}/{ltm_count+stm_count+optional_facts} + {len(history)} 条对话）",
            content=l5_full_for_inspector,
            estimated_tokens=l5_tokens,
            meta={"hem": len(hems), "ltm": ltm_count, "stm": stm_count, "history_messages": len(history)},
        ),
        PromptLayerItem(
            layer="L6",
            title="玩家本轮行动输入",
            content=user_text.strip() or "（预览模式：可在上方输入模拟行动以测试动态世界书触发）",
            estimated_tokens=estimate_tokens(user_text.strip()),
            meta={},
        ),
    ]

    total_tokens = sum(message_cost(m) for m in messages)
    overflow = total_tokens > input_budget
    error = (f"核心提示约需 {total_tokens} Token，预留输出 {reserved}，超过上下文窗口 {window}。"
             "请在模型设置中调整上下文或输出上限，或精简预设和长设定。") if overflow else ""
    preview = PromptPreviewResponse(
        save_id=save_id,
        era=save.era,
        active_preset_name=preset_name,
        sampling_params=sampling_dict,
        total_estimated_tokens=total_tokens,
        layers=layers,
        triggered_worldbook=triggered_wb,
        hem_count=len(hems),
        ltm_count=ltm_count,
        stm_count=stm_count,
        history_turns_included=kept,
        context_window=window, reserved_output=reserved, input_budget=input_budget,
        budget_error=error, memory_budget=memory_budget, recalled=recalled,
        omitted_npcs=len(known) - len(npc_lines),
        messages=messages,
    )

    return AssembledPromptResult(
        messages=messages,
        sampling_params=sampling_dict,
        preview=preview,
    )


def build_opening_prompt(
    conn: sqlite3.Connection,
    *,
    save_id: int,
    opening_pitch_override: str = "",
    ooc_directive: str = "",
) -> AssembledPromptResult:
    """Assemble full L1-L6 prompt specifically for AI-initiated Turn #1 opening narrative."""
    full_state = load_save_full_state(conn, save_id)
    pitch = (opening_pitch_override or full_state.save.opening_pitch or "").strip()
    _, wc_min, wc_max = resolve_word_count_guidance(
        full_state.save.target_word_count,
        full_state.save.custom_word_min,
        full_state.save.custom_word_max,
    )
    opening_instruction = (
        "【开场序幕生成指令】\n"
        f"这是本存档的第 1 段正式开场剧情，请你作为 DM 直接拉开冒险序幕（约 {wc_min}–{wc_max} 字）：\n"
        "1. 紧扣下方玩家确认的【开场剧情简介】、L1 既定世界真相（含任何开局前蝴蝶效应！）与当前时间、季节、天气、地点，写出极具画面感与代入感的环境描写和开场契机；\n"
        "2. 自然引出 1 个眼前的互动人物、事件钩子或探索方向，并在结尾清晰留出供玩家行动与抉择的空间；\n"
        "3. 严禁替主角说出长段台词或替玩家做出关键决定，严格遵守当前锁定的叙事人称与文风预设。"
    )
    if pitch:
        opening_instruction += f"\n\n【玩家已确认接受的开场剧情简介】\n{pitch}"
    return build_six_layer_prompt(
        conn,
        save_id=save_id,
        user_text=opening_instruction,
        history_limit=0,
        ooc_directive=ooc_directive,
    )

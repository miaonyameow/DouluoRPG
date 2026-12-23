from __future__ import annotations

import json
import sqlite3

from app.services.context_recall import agent_memories
from app.services.revision import revision, begin_checked
from app.db import db_session
from app.schemas.director import DirectorStateResponse
from app.services.llm_router import chat_completion
from app.services.state_validator import extract_and_clean_json
from app.services.world_simulator import load_director_state

STAGNATION_THRESHOLD = {
    "strong": 2,
    "medium": 3,
    "sandbox": 999999,
}


def consume_director_cue(conn: sqlite3.Connection, save_id: int) -> None:
    """Clear one-shot invisible director cue after Narrator consumes it in stream_turn."""
    conn.execute(
        """
        UPDATE director_outlines
        SET last_director_cue = '', updated_at = CURRENT_TIMESTAMP
        WHERE save_id = ? AND last_director_cue != ''
        """,
        (save_id,),
    )


def evaluate_turn_pacing(conn: sqlite3.Connection, save_id: int, *, progressed: bool) -> str | None:
    """
    Anti-stagnation detector called after State Clerk settles a turn:
      - `strong`: triggers director cue after 2 stagnant turns
      - `medium`: triggers director cue after 3 stagnant turns (default)
      - `sandbox`: disables director cues completely (living world simulation still works)
    Returns the generated cue if triggered, else None.
    """
    state = load_director_state(conn, save_id)
    intensity = state.director_intensity
    if intensity == "sandbox":
        conn.execute(
            "UPDATE director_outlines SET stagnation_counter = 0, last_director_cue = '' WHERE save_id = ?",
            (save_id,),
        )
        return None

    if progressed:
        conn.execute(
            "UPDATE director_outlines SET stagnation_counter = 0, updated_at = CURRENT_TIMESTAMP WHERE save_id = ?",
            (save_id,),
        )
        return None

    new_cnt = state.outline.stagnation_counter + 1
    threshold = STAGNATION_THRESHOLD.get(intensity, 3)

    if new_cnt >= threshold:
        active_beat = next(
            (b.beat for b in state.outline.arc_beats if b.status in ("active", "todo", "revised")),
            state.outline.current_arc_title or "下一阶段主线",
        )
        cue = (
            f"当前场景已连续 {new_cnt} 回合缺乏实质推进。请在本轮通过外部传信、突发遭遇、"
            f"江湖传闻或自然切镜引入新矛盾，顺势将剧情牵引向「{active_beat}」，切勿替玩家做决定。"
        )
        conn.execute(
            """
            UPDATE director_outlines
            SET stagnation_counter = 0, last_director_cue = ?, updated_at = CURRENT_TIMESTAMP
            WHERE save_id = ?
            """,
            (cue, save_id),
        )
        return cue

    conn.execute(
        "UPDATE director_outlines SET stagnation_counter = ?, updated_at = CURRENT_TIMESTAMP WHERE save_id = ?",
        (new_cnt, save_id),
    )
    return None


async def regenerate_director_outline(save_id: int, player_goal: str) -> DirectorStateResponse:
    """Generate or revise a living story outline based on player_goal, era, and current butterflies."""
    with db_session() as conn:
        expected = revision(conn, save_id)
        state = load_director_state(conn, save_id)
        events = agent_memories(conn, save_id, "director",
                                " ".join([player_goal, state.outline.player_goal, state.outline.current_arc_title]))
        char_row = conn.execute("SELECT name, title, long_lore FROM characters WHERE save_id = ?", (save_id,)).fetchone()

    char_name = str(char_row["name"]) if char_row else "主角"
    goal_clean = player_goal.strip() or state.outline.player_goal.strip() or f"{char_name}在斗罗大陆闯出自己的传奇"

    arc_title = ""
    beats: list[dict[str, str]] = []
    threads: list[str] = []

    try:
        raw = await chat_completion(
            "world_director",
            [
                {
                    "role": "system",
                    "content": (
                        "你是《斗罗大陆》AI 跑团的【幕后剧情导演】。\n"
                        "请根据主角核心目标、当前时代与已发生的蝴蝶效应，规划一个活大纲。\n"
                        "只输出严格合法 JSON：\n"
                        "{\n"
                        '  "current_arc_title": "当前篇章标题（10-20字）",\n'
                        '  "arc_beats": [{"beat": "阶段节点描述", "status": "active|todo"}],\n'
                        '  "long_term_threads": ["暗线伏笔1", "暗线伏笔2"]\n'
                        "}\n"
                        "要求：arc_beats 包含 4 个阶段节点（第 1 条为 active，其余为 todo）。"
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "era": state.era,
                            "protagonist": char_name,
                            "player_goal": goal_clean,
                            "相关往事（未了事项优先，保守角色秘密）": events,
                            "existing_butterflies": [b.world_truth for b in state.butterfly_logs[:5]],
                            "pending_events": [e.title for e in state.world_events if e.status == "pending"][:5],
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
            temperature=0.5, output="director",
        )
        data = extract_and_clean_json(raw)
        arc_title = str(data.get("current_arc_title") or "").strip()
        for idx, b in enumerate(data.get("arc_beats") or []):
            if isinstance(b, dict) and str(b.get("beat") or "").strip():
                st = b.get("status", "active" if idx == 0 else "todo")
                if st not in ("todo", "active", "done", "revised"):
                    st = "todo"
                beats.append({"beat": str(b["beat"]).strip(), "status": st})
        for t in data.get("long_term_threads") or []:
            if str(t).strip():
                threads.append(str(t).strip())
    except Exception:
        pass

    if not arc_title or not beats:
        arc_title = f"破局之路·{goal_clean[:16]}"
        beats = [
            {"beat": f"围绕目标「{goal_clean[:24]}」收集关键情报并站稳脚跟", "status": "active"},
            {"beat": "结识关键同盟或介入原著核心机缘争夺", "status": "todo"},
            {"beat": "化解势力阻挠并突破重要魂环/战力瓶颈", "status": "todo"},
            {"beat": "迎来本篇章高潮对决，正式改写时代格局", "status": "todo"},
        ]
        threads = [
            f"主角核心目标暗线：{goal_clean[:40]}",
            "原著既定节点的蝴蝶效应连锁反应",
        ]

    with db_session() as conn:
        begin_checked(conn, save_id, expected)
        conn.execute(
            """
            UPDATE director_outlines
            SET player_goal = ?, current_arc_title = ?, arc_beats_json = ?,
                long_term_threads_json = ?, stagnation_counter = 0,
                updated_at = CURRENT_TIMESTAMP
            WHERE save_id = ?
            """,
            (
                goal_clean,
                arc_title,
                json.dumps(beats, ensure_ascii=False),
                json.dumps(threads, ensure_ascii=False),
                save_id,
            ),
        )
        return load_director_state(conn, save_id)

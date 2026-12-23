from __future__ import annotations

from app.schemas.game import DanmakuBundle, DanmakuComment
from app.services.llm_router import chat_completion
from app.services.state_validator import extract_and_clean_json

PIXEL_DANMAKU_PALETTE = [
    "#f5d061",  # gold
    "#7dd3fc",  # sky cyan
    "#f472b6",  # pink
    "#86efac",  # mint green
    "#c4b5fd",  # purple
    "#fdba74",  # amber
    "#e6e1d6",  # warm white
]


async def generate_turn_danmaku(
    *,
    era: str,
    protagonist_name: str,
    npc_names: list[str],
    latest_hem: str,
    narrative_text: str,
) -> DanmakuBundle:
    """
    Isolated retro pixel-TV Danmaku Agent.
    - Uses `danmaku` role (fallback chain: danmaku -> state_clerk -> default).
    - Receives ONLY current narrative + protagonist/NPC names + one relevant visible world fact.
    - NEVER leaks into any future Narrator / Clerk / Director prompt!
    """
    system_prompt = (
        "你是《斗罗大陆》复古像素直播间里的【弹幕氛围生成器（Danmaku Agent）】。\n"
        "请你根据刚刚发生的一回合剧情正文，模拟 6–8 名看热闹的弹幕观众，输出严格 JSON 格式的弹幕包。\n"
        "【规则】\n"
        "1. 只输出一个合法 JSON 对象，不要有任何解释或多余字符；\n"
        "2. 必须包含 `room_title`（直播间标题，8–18 字）、`highlight_tag`（高光标签，3–8 字）与 `comments` 数组（6–8 条）；\n"
        "3. 每条弹幕格式：`{\"user\": \"搞笑网名\", \"text\": \"12-28字简短玩梗吐槽或喝彩\", \"color\": \"#hex\"}`；\n"
        "4. 严禁剧透尚未发生的原著未来剧情，只能针对刚读到的本轮正文吐槽、玩梗或分析。\n"
        "【示例结构】\n"
        "{\n"
        '  "room_title": "星斗外围：这波魂环稳了？",\n'
        '  "highlight_tag": "名场面预警",\n'
        '  "comments": [\n'
        '    {"user": "千年曼陀罗蛇", "text": "主播这波走位有点东西啊，魂环看着都发抖", "color": "#f5d061"}\n'
        "  ]\n"
        "}"
    )

    user_prompt = (
        f"时代：{era}\n"
        f"主角简称：{protagonist_name}\n"
        f"在场/已结识角色：{'、'.join(npc_names[:8]) or '暂无'}\n"
        + (f"相关世界事实：{latest_hem}\n" if latest_hem else "")
        + f"\n【本轮剧情正文】\n{narrative_text[:2400]}"
    )

    raw = await chat_completion(
        "danmaku",
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.9, output="danmaku",
    )
    data = extract_and_clean_json(raw)
    raw_comments = data.get("comments") if isinstance(data.get("comments"), list) else []

    cleaned_comments: list[DanmakuComment] = []
    for idx, item in enumerate(raw_comments[:8]):
        if isinstance(item, str) and item.strip():
            cleaned_comments.append(
                DanmakuComment(
                    user=f"吃瓜魂师{idx + 1}",
                    text=item.strip()[:40],
                    color=PIXEL_DANMAKU_PALETTE[idx % len(PIXEL_DANMAKU_PALETTE)],
                )
            )
        elif isinstance(item, dict):
            txt = str(item.get("text") or "").strip()
            if not txt:
                continue
            usr = str(item.get("user") or f"魂师弹幕{idx + 1}").strip()[:14]
            col = str(item.get("color") or "").strip()
            if not col.startswith("#") or len(col) not in (4, 7):
                col = PIXEL_DANMAKU_PALETTE[idx % len(PIXEL_DANMAKU_PALETTE)]
            cleaned_comments.append(DanmakuComment(user=usr, text=txt[:44], color=col))

    return DanmakuBundle(
        room_title=str(data.get("room_title") or f"{protagonist_name}的斗罗实况间").strip()[:28],
        highlight_tag=str(data.get("highlight_tag") or "精彩回合").strip()[:12],
        comments=cleaned_comments,
    )

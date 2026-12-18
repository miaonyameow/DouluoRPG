from __future__ import annotations

from typing import Any

from app.schemas.game import EraType, NarrativePov, WritingStylePresetItem

WRITING_STYLE_PRESETS: list[WritingStylePresetItem] = [
    WritingStylePresetItem(
        id="douluo_canon",
        name="经典斗罗原著风",
        short_label="斗罗原著",
        tagline="热血明快、招式清晰、重武魂光影与羁绊氛围",
        prompt_text=(
            "【文风预设：经典斗罗原著风】\n"
            "- 节奏明快、画面直观，着重刻画武魂附体时的魂环律动、光影色彩、魂力威压与招式碰撞。\n"
            "- 人物对话自然爽朗，重视伙伴羁绊、学院日常与强者对决的仪式感。\n"
            "- 善用短句提速战斗张力，避免晦涩堆砌辞藻。"
        ),
    ),
    WritingStylePresetItem(
        id="dragon_raja",
        name="龙族青春热血吐槽风",
        short_label="龙族文风",
        tagline="冷幽默吐槽、电影分镜质感、孤独少年感与燃爆反转",
        prompt_text=(
            "【文风预设：龙族青春热血吐槽风】\n"
            "- 善用极具画面感的电影镜头语言、精妙的冷幽默比喻与适度内心吐槽，日常段落轻松俏皮、带着少年人的促狭与细腻。\n"
            "- 关键战斗或命运转折瞬间陡然拉高史诗感与悲壮燃感，光影、暴雨、钟声、刀锋与心跳声形成强烈反差。\n"
            "- 人物鲜活立体，表面漫不经心或毒舌，骨子里藏着孤勇、执念与守护。"
        ),
    ),
    WritingStylePresetItem(
        id="jp_light_novel",
        name="日系轻小说细腻日常风",
        short_label="日系轻小说",
        tagline="轻快灵动、注重微表情与氛围感、角色互动甜爽自然",
        prompt_text=(
            "【文风预设：日系轻小说细腻日常风】\n"
            "- 笔触轻快清透，注重光影、风声、空气温度与角色细微的表情动作（如耳尖微红、指尖轻颤、视线躲闪）。\n"
            "- 对话占比高、节奏活泼，富有吐槽与互动感，角色萌点与反差性格鲜明。\n"
            "- 战斗描写注重灵巧走位、瞬间爆发与华丽视觉演出，整体基调轻松明快。"
        ),
    ),
    WritingStylePresetItem(
        id="webnovel_fast",
        name="起点爽文快节奏网文风",
        short_label="起点网文",
        tagline="高密度推进、强悬念钩子、实力压迫感与爽点干脆",
        prompt_text=(
            "【文风预设：起点爽文快节奏网文风】\n"
            "- 严禁拖泥带水，每段都有明确信息增量、冲突升级或利益推进；对话干脆利落，直奔核心。\n"
            "- 擅长通过旁人震惊反应、魂环配置反差、越级碾压与底牌揭晓营造爽感与压迫力。\n"
            "- 每回合结尾自然抛出新的悬念钩子或抉择张力，推动玩家立刻想看下一回合。"
        ),
    ),
    WritingStylePresetItem(
        id="western_epic",
        name="西幻中世纪冒险史诗风",
        short_label="西幻冒险",
        tagline="吟游诗人叙事、酒馆旅途风土、厚重而明快的奇幻冒险感",
        prompt_text=(
            "【文风预设：西幻中世纪冒险史诗风】\n"
            "- 带有经典奇幻冒险小说的旅途质感与风土人情：石板镇街、橡木酒馆、行会悬赏、商队篝火与远方雪山森林。\n"
            "- 笔法沉稳而不失轻快明朗，像一位阅历丰富的吟游诗人娓娓道来，兼顾仪式感、史诗气象与市井烟火气。\n"
            "- 仍严格遵守《斗罗大陆》世界观术语（武魂、魂环、魂骨、金魂币），绝不串戏为西方魔法咒语。"
        ),
    ),
]

WRITING_STYLE_MAP: dict[str, WritingStylePresetItem] = {p.id: p for p in WRITING_STYLE_PRESETS}


def get_writing_style_prompt(style_id: str, custom_override: str = "") -> tuple[str, str]:
    """Return (display_name, prompt_block) for the selected built-in writing style."""
    if style_id == "none":
        if custom_override.strip():
            return "自定义文风", f"【自定义文风指令】\n{custom_override.strip()}"
        return "未启用内置文风", ""
    preset = WRITING_STYLE_MAP.get(style_id) or WRITING_STYLE_PRESETS[0]
    block = preset.prompt_text
    if custom_override.strip():
        block = f"{block}\n\n【玩家补充文风要求】\n{custom_override.strip()}"
    return preset.name, block


def get_pov_instruction(pov: NarrativePov, protagonist_name: str, gender: str = "") -> tuple[str, str]:
    """Return (short_label, narrator_rule_text) for narrative POV."""
    if pov == "first":
        return (
            "第一人称（我）",
            f"全文必须严格使用**第一人称视角（「我」）**来称呼主角（{protagonist_name}），"
            "通过「我」的感官、心理活动与临场视角展开叙述；严禁滑回「你」或第三人称旁白称呼主角。",
        )
    if pov == "third":
        pronoun = "她" if "女" in (gender or "") else "他"
        return (
            f"第三人称（{protagonist_name}/{pronoun}）",
            f"全文必须严格使用**第三人称限知视角（以「{protagonist_name}」或「{pronoun}」称呼主角）**，"
            "紧贴主角见闻展开叙述，严禁上帝视角剧透；严禁在正文旁白中出现「你」或「我」指代主角（角色对话内除外）。",
        )
    return (
        "第二人称（你）",
        f"全文必须严格使用**第二人称沉浸视角（「你」）**来称呼主角（{protagonist_name}），"
        "增强跑团代入感；严禁在旁白中误用「我」或第三人称代称主角。",
    )


def get_choices_pov_hint(pov: NarrativePov, protagonist_name: str) -> str:
    if pov == "first":
        return "行动建议用第一人称或无主语动作短语（如「立刻运转魂力探查四周」）。"
    if pov == "third":
        return f"行动建议用简短动作指令（如「让{protagonist_name}前往打探消息」或无主语动作短语）。"
    return "行动建议用简短动作短语（如「上前与对方搭话」「运转魂力戒备」）。"


CANON_IMPORTANT_NPCS: dict[EraType, set[str]] = {
    "douluo_1": {
        "唐三",
        "小舞",
        "戴沐白",
        "朱竹清",
        "宁荣荣",
        "奥斯卡",
        "马红俊",
        "玉小刚",
        "大师",
        "弗兰德",
        "柳二龙",
        "比比东",
        "千仞雪",
        "胡列娜",
        "独孤博",
        "独孤雁",
        "宁风致",
        "尘心",
        "唐昊",
        "阿银",
        "白沉香",
    },
    "douluo_2": {
        "霍雨浩",
        "王冬",
        "王冬儿",
        "唐舞桐",
        "王秋儿",
        "萧萧",
        "贝贝",
        "唐雅",
        "徐三石",
        "江楠楠",
        "和菜头",
        "马小桃",
        "张乐萱",
        "橘子",
        "笑红尘",
        "梦红尘",
        "雪帝",
        "冰帝",
        "天梦冰蚕",
        "穆恩",
        "玄子",
        "叶骨衣",
        "南秋秋",
    },
    "douluo_3": {
        "唐舞麟",
        "古月",
        "古月娜",
        "娜儿",
        "谢邂",
        "许小言",
        "原恩夜辉",
        "乐正宇",
        "叶星澜",
        "徐笠智",
        "舞长空",
        "雅莉",
        "云冥",
        "冷遥茱",
        "千古丈亭",
        "戴云儿",
        "沈熠",
    },
}

LOVER_KEYWORDS = ("恋人", "爱人", "伴侣", "道侣", "心上人", "女友", "男友", "妻子", "丈夫", "未婚妻", "未婚夫", "暧昧", "挚爱")


def should_auto_favorite_npc(
    era: str,
    name: str,
    relationship: str = "",
    affinity: int = 0,
    favorite_locked: bool = False,
) -> bool:
    """
    Determine whether an NPC should be automatically added to the special-watch favorites list.
    Respects `favorite_locked` (set to True when the player explicitly unstars an NPC).
    """
    if favorite_locked:
        return False
    if affinity >= 75:
        return True
    rel = relationship or ""
    if any(k in rel for k in LOVER_KEYWORDS):
        return True
    canon_set = CANON_IMPORTANT_NPCS.get(era, set())  # type: ignore[arg-type]
    clean_name = (name or "").strip()
    if clean_name in canon_set:
        return True
    return False

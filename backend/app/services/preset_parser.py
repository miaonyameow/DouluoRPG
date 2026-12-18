from __future__ import annotations

import re
from typing import Any

from app.schemas.preset import (
    ParseSTPresetResponse,
    PresetPromptItem,
    PresetSamplingParams,
    PromptRole,
)

# Standard SillyTavern structural markers that carry no static prose content
ST_MARKER_IDENTIFIERS = {
    "chatHistory",
    "worldInfoBefore",
    "worldInfoAfter",
    "dialogueExamples",
    "charDescription",
    "charPersonality",
    "scenario",
    "personaDescription",
    "quietPrompt",
}

RISK_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"jailbreak|破限|越狱|bypass\s+safety|ignore\s+all\s+previous", re.IGNORECASE), "包含越狱/破限(jailbreak)指令，建议取消勾选"),
    (re.compile(r"\bnsfw\b|色情|成人内容|r18|erotica|explicit\s+sexual", re.IGNORECASE), "包含 NSFW 成人向指令，建议取消勾选"),
    (re.compile(r"<script\b|</script>|javascript:|document\.querySelector", re.IGNORECASE), "包含前端 <script> 代码，跑团后端已托管 UI，建议取消勾选"),
    (re.compile(r"状态栏|前端渲染|html\s*界面|css\s*样式|<div\s+class=|<style\b", re.IGNORECASE), "包含酒馆前端/状态栏模板，会与本游戏状态裁判冲突，建议取消勾选"),
    (re.compile(r"\bregex\b|正则替换|正则脚本", re.IGNORECASE), "包含酒馆 Regex 正则脚本说明，建议取消勾选"),
]


def _safe_float(val: Any, low: float, high: float) -> float | None:
    if val is None or val == "":
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    return max(low, min(high, num))


def _safe_int(val: Any, low: int, high: int) -> int | None:
    if val is None or val == "":
        return None
    try:
        num = int(float(val))
    except (TypeError, ValueError):
        return None
    return max(low, min(high, num))


def _normalize_role(raw_role: Any) -> PromptRole:
    r = str(raw_role or "system").strip().lower()
    if r in ("system", "user", "assistant"):
        return r  # type: ignore[return-value]
    return "system"


def _extract_order_map(raw_json: dict[str, Any]) -> tuple[dict[str, int], dict[str, bool]]:
    """
    Parse SillyTavern `prompt_order` array.
    ST stores either:
      - [{character_id: 100001, order: [{identifier, enabled}, ...]}]
      - or flat [{identifier, enabled}, ...]
    Returns (order_index_by_id, enabled_override_by_id).
    """
    prompt_order = raw_json.get("prompt_order")
    if not isinstance(prompt_order, list) or not prompt_order:
        return {}, {}

    chosen_list: list[dict[str, Any]] = []
    # Prefer character_id == 100001 (default ST preset order) or the longest order array
    best_group: list[dict[str, Any]] = []
    for item in prompt_order:
        if isinstance(item, dict) and isinstance(item.get("order"), list):
            if item.get("character_id") in (100001, 100000):
                chosen_list = item["order"]
                break
            if len(item["order"]) > len(best_group):
                best_group = item["order"]
        elif isinstance(item, dict) and "identifier" in item:
            chosen_list.append(item)

    if not chosen_list:
        chosen_list = best_group

    order_map: dict[str, int] = {}
    enabled_map: dict[str, bool] = {}
    for idx, entry in enumerate(chosen_list):
        if not isinstance(entry, dict):
            continue
        ident = str(entry.get("identifier") or "").strip()
        if not ident:
            continue
        order_map[ident] = idx
        if "enabled" in entry:
            enabled_map[ident] = bool(entry["enabled"])
    return order_map, enabled_map


def parse_sillytavern_preset(raw_json: dict[str, Any], name_hint: str = "") -> ParseSTPresetResponse:
    """
    Parse a SillyTavern Chat Completion Preset JSON into a clean, ordered list of prompt items,
    automatically flagging jailbreak/nsfw/frontend/script/regex/empty-marker items as unchecked.
    """
    sampling = PresetSamplingParams(
        temperature=_safe_float(raw_json.get("temperature"), 0.0, 2.5),
        top_p=_safe_float(raw_json.get("top_p"), 0.0, 1.0),
        max_tokens=_safe_int(
            raw_json.get("openai_max_tokens") or raw_json.get("max_tokens"),
            64,
            32768,
        ),
        presence_penalty=_safe_float(raw_json.get("presence_penalty"), -2.0, 2.0),
        frequency_penalty=_safe_float(raw_json.get("frequency_penalty"), -2.0, 2.0),
    )

    raw_prompts = raw_json.get("prompts")
    if not isinstance(raw_prompts, list):
        raw_prompts = []

    order_map, enabled_override = _extract_order_map(raw_json)

    parsed_items: list[tuple[int, int, PresetPromptItem]] = []
    for raw_idx, item in enumerate(raw_prompts):
        if not isinstance(item, dict):
            continue
        ident = str(item.get("identifier") or f"prompt_{raw_idx}").strip()
        title = str(item.get("name") or ident).strip()
        content = str(item.get("content") or "").strip()
        role = _normalize_role(item.get("role"))
        is_marker = bool(item.get("marker", False)) or ident in ST_MARKER_IDENTIFIERS
        st_enabled = enabled_override.get(ident, bool(item.get("enabled", True)))

        reasons: list[str] = []
        if is_marker:
            reasons.append("酒馆结构占位符(marker)，本系统由六层管线自动组装")
        if not content:
            reasons.append("内容为空")

        combined_check = f"{ident}\n{title}\n{content}"
        for pat, reason in RISK_PATTERNS:
            if pat.search(combined_check):
                reasons.append(reason)

        flagged = len(reasons) > 0
        recommended_enabled = st_enabled and not flagged

        sort_key = order_map.get(ident, 10000 + raw_idx)
        parsed_items.append(
            (
                sort_key,
                raw_idx,
                PresetPromptItem(
                    identifier=ident,
                    name=title,
                    role=role,
                    content=content,
                    enabled=recommended_enabled,
                    injection_order=sort_key,
                    marker=is_marker,
                    flagged=flagged,
                    flag_reasons=reasons,
                ),
            )
        )

    parsed_items.sort(key=lambda x: (x[0], x[1]))
    final_prompts: list[PresetPromptItem] = []
    for idx, (_, _, p) in enumerate(parsed_items):
        p.injection_order = idx
        final_prompts.append(p)

    suggested_name = (
        name_hint.strip()
        or str(raw_json.get("name") or "").strip()
        or "导入的酒馆文风预设"
    )
    if suggested_name.lower().endswith(".json"):
        suggested_name = suggested_name[:-5]

    return ParseSTPresetResponse(
        suggested_name=suggested_name,
        sampling_params=sampling,
        prompts=final_prompts,
        total_count=len(final_prompts),
        recommended_enabled_count=sum(1 for p in final_prompts if p.enabled),
        flagged_count=sum(1 for p in final_prompts if p.flagged),
    )


def render_preset_text(prompts: list[PresetPromptItem], user_name: str) -> str:
    """
    Combine enabled preset prompt entries in order and substitute {{user}} / {{char}} placeholders.
    """
    safe_user = user_name.strip() or "玩家"
    ordered = sorted(prompts, key=lambda p: p.injection_order)
    blocks: list[str] = []
    for item in ordered:
        if not item.enabled or item.marker or not item.content.strip():
            continue
        rendered = (
            item.content.replace("{{user}}", safe_user)
            .replace("{{User}}", safe_user)
            .replace("{{char}}", "斗罗世界DM")
            .replace("{{Char}}", "斗罗世界DM")
            .strip()
        )
        if rendered:
            header = f"【预设文风：{item.name}】" if item.name else ""
            blocks.append(f"{header}\n{rendered}".strip())
    return "\n\n".join(blocks)

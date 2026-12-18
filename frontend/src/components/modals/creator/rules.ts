import type {
  EraType, QualityGrade, RingColorDraft, SpecialTalentCategory,
} from "../../../api/client.ts";

export const ERA_META: Record<EraType, { label: string; defaultYear: number; defaultDate: string; defaultLoc: string }> = {
  douluo_1: {
    label: "斗一 · 史莱克七怪时代（2637–2657）",
    defaultYear: 2637,
    defaultDate: "斗罗历2637年6月",
    defaultLoc: "圣魂村",
  },
  douluo_2: {
    label: "斗二 · 绝世唐门时代（12650–12664）",
    defaultYear: 12650,
    defaultDate: "斗罗历12650年6月",
    defaultLoc: "星斗大森林外围",
  },
  douluo_3: {
    label: "斗三 · 龙王传说时代（22650–22669）",
    defaultYear: 22650,
    defaultDate: "斗罗历22650年6月",
    defaultLoc: "傲来城",
  },
};

export const QUALITY_OPTIONS: Array<{ grade: QualityGrade; label: string }> = [
  { grade: "D", label: "D · 废武魂" },
  { grade: "C", label: "C · 普通武魂" },
  { grade: "B", label: "B · 高级武魂" },
  { grade: "A", label: "A · 顶级武魂" },
  { grade: "S", label: "S · 超级武魂" },
  { grade: "SS", label: "SS · 神级武魂" },
];

export const QUALITY_LABEL_MAP: Record<QualityGrade, string> = {
  D: "废武魂",
  C: "普通武魂",
  B: "高级武魂",
  A: "顶级武魂",
  S: "超级武魂",
  SS: "神级武魂",
};

export const TALENT_CATEGORIES: SpecialTalentCategory[] = ["体质/机缘", "领域", "秘法/自创技", "魂骨/血脉"];

export const RING_COLOR_OPTIONS: Array<{
  value: RingColorDraft;
  label: string;
}> = [
  {
    value: "auto",
    label: "自动 / 由 AI 决定",
  },
  {
    value: "white",
    label: "白 · 十年 (10–99)",
  },
  {
    value: "yellow",
    label: "黄 · 百年 (100–999)",
  },
  {
    value: "purple",
    label: "紫 · 千年 (1000–9999)",
  },
  {
    value: "black",
    label: "黑 · 万年 (1万–9.9万)",
  },
  {
    value: "red",
    label: "红 · 十万年 (10万–99万)",
  },
  {
    value: "gold",
    label: "金 · 百万年 (100万+)",
  },
];

export function detectAwakeningTimeline(eventKey: string, title?: string): boolean {
  const key = (eventKey || "").toLowerCase();
  const t = title || "";
  return key.includes("awakening") || t.includes("觉醒");
}

export function expectedInitialRingCount(soulPower: number, isAwakeningStart: boolean): number {
  if (isAwakeningStart || soulPower <= 10) return 0;
  return Math.min(9, Math.floor((soulPower - 1) / 10));
}

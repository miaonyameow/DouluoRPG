import type { AvatarConfig, SoulBoneSlot } from "../../api/client";

export const DEFAULT_AVATAR_CONFIG: AvatarConfig = {
  body_type: "masculine",
  skin_tone: "#f3cfa6",
  hair_style: "spiky",
  hair_color: "#222533",
  eye_color: "#2f78c4",
  outfit_style: "adventurer",
  outfit_primary: "#e8a838",
  outfit_secondary: "#38bdf8",
  accessory: "none",
};

export const AURA_THEMES: Array<{
  id: string;
  label: string;
  primary: string;
  secondary: string;
}> = [
  { id: "amber", label: "炽金魂焰", primary: "#f59e0b", secondary: "#38bdf8" },
  { id: "azure", label: "极冰灵脉", primary: "#38bdf8", secondary: "#a5f3fc" },
  { id: "crimson", label: "杀神绯焰", primary: "#ef4444", secondary: "#f59e0b" },
  { id: "violet", label: "紫极星辉", primary: "#a855f7", secondary: "#38bdf8" },
  { id: "emerald", label: "生灵翠光", primary: "#10b981", secondary: "#facc15" },
];

export const SOUL_BONE_SLOT_META: Array<{ slot: SoulBoneSlot; short: string; label: string }> = [
  { slot: "head", short: "头部", label: "头部魂骨" },
  { slot: "torso", short: "躯干", label: "躯干魂骨" },
  { slot: "left_arm", short: "左臂", label: "左臂魂骨" },
  { slot: "right_arm", short: "右臂", label: "右臂魂骨" },
  { slot: "left_leg", short: "左腿", label: "左腿魂骨" },
  { slot: "right_leg", short: "右腿", label: "右腿魂骨" },
  { slot: "external", short: "外附", label: "外附魂骨" },
];

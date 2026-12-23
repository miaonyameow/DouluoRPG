export type AgentRole = "default" | "narrator" | "state_clerk" | "world_director" | "danmaku";
export type EraType = "douluo_1" | "douluo_2" | "douluo_3";
export type RingColor = "white" | "yellow" | "purple" | "black" | "red" | "gold";
export type RingColorDraft = RingColor | "auto";
export type QualityGrade = "D" | "C" | "B" | "A" | "S" | "SS";
export type SpecialTalentCategory = "体质/机缘" | "领域" | "秘法/自创技" | "魂骨/血脉";
export type StoryFontSize = "sm" | "md" | "lg" | "xl";
export type NarrativePov = "first" | "second" | "third";
export type WordCountPreset = "compact" | "standard" | "rich" | "epic" | "custom";
export type CotDepthPreset = "compact" | "deep" | "ultra";
export type CritiqueMode = "rewrite_current" | "next_turn";
export type SoulBoneSlot =
  "head" | "torso" | "left_arm" | "right_arm" | "left_leg" | "right_leg" | "external";
export type UiTheme = "bright" | "dark";

export interface WritingStylePresetItem {
  id: string;
  name: string;
  short_label: string;
  tagline: string;
  prompt_text: string;
}

export interface FetchModelsResponse {
  models: string[];
  error: string | null;
}

export interface ModelTestResult {
  protocol: Connection["protocol"];
  model: string;
  modelVersion?: string;
}

export interface GenerationTestResult {
  ok: boolean;
  narrator?: ModelTestResult;
  state_clerk?: ModelTestResult;
}

export type Pricing = {
  currency?: "USD" | "CNY";
  input?: number | null;
  output?: number | null;
  cached?: number | null;
  write?: number | null;
};
export interface Connection {
  pricing?: Pricing;
  fallback_role?: AgentRole | null;
  protocol: "openai" | "vertex" | "gemini" | "anthropic";
  auth?: "key" | "service_account" | "adc" | "express" | "relay_key" | "relay_bearer";
  project?: string;
  location?: string;
}
export interface ApiProfileItem {
  connection?: Connection;
  role: AgentRole;
  enabled: boolean;
  base_url: string;
  api_key: string;
  has_api_key?: boolean;
  clear_api_key?: boolean;
  model_name: string;
  extra_params: Record<string, unknown>;
}

export interface ModelCall {
  currency?: string | null;
  estimated_cost?: number | null;
  thought_tokens?: number | null;
  cache_write_tokens?: number | null;
  protocol: string;
  failover_from?: string | null;
  http_status?: number | null;
  role: AgentRole;
  model: string;
  streaming: boolean;
  reused: boolean;
  status: string;
  elapsed_ms: number;
  first_text_ms: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  cached_tokens: number | null;
  fallback: boolean;
}

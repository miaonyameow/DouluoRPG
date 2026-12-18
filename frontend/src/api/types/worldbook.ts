export type WorldbookLayer = "universe" | "era" | "dynamic";
export type WorldbookEraScope = "all" | "douluo_1" | "douluo_2" | "douluo_3" | "douluo_4" | "god_realm";
export type WorldbookVisibility = "public" | "hidden_in_d1_d2" | "secret_truth";

export interface PresetSamplingParams {
  temperature?: number | null;
  top_p?: number | null;
  max_tokens?: number | null;
  presence_penalty?: number | null;
  frequency_penalty?: number | null;
}

export interface PresetPromptItem {
  identifier: string;
  name: string;
  role: "system" | "user" | "assistant";
  content: string;
  enabled: boolean;
  injection_order: number;
  marker: boolean;
  flagged: boolean;
  flag_reasons: string[];
}

export interface ParseSTPresetResponse {
  suggested_name: string;
  sampling_params: PresetSamplingParams;
  prompts: PresetPromptItem[];
  total_count: number;
  recommended_enabled_count: number;
  flagged_count: number;
}

export interface PresetItem {
  id: number;
  name: string;
  sampling_params: PresetSamplingParams;
  prompts: PresetPromptItem[];
  is_active: boolean;
  created_at: string;
}

export interface WorldbookEntryItem {
  id: number;
  save_id: number | null;
  layer: WorldbookLayer;
  era_scope: string;
  era_visibility: WorldbookVisibility;
  title: string;
  keywords: string[];
  content: string;
  enabled: boolean;
  priority: number;
}

export interface WorldbookEntryPayload {
  save_id?: number | null;
  layer: WorldbookLayer;
  era_scope: WorldbookEraScope;
  era_visibility: WorldbookVisibility;
  title: string;
  keywords: string[];
  content: string;
  enabled: boolean;
  priority: number;
}

export interface TriggeredWorldbookMeta {
  id: number;
  layer: string;
  title: string;
  era_visibility: string;
  matched_keywords: string[];
  estimated_tokens: number;
}

export interface PromptLayerItem {
  layer: string;
  title: string;
  content: string;
  estimated_tokens: number;
  meta: Record<string, unknown>;
}

export interface PromptPreviewResponse {
  save_id: number;
  era: string;
  active_preset_name: string | null;
  sampling_params: Record<string, unknown>;
  context_window: number;
  reserved_output: number;
  input_budget: number;
  memory_budget: number;
  budget_error: string;
  omitted_npcs: number;
  recalled: Array<{
    memory_id: number;
    memory_type: string;
    start_turn: number;
    end_turn: number;
    from_archive: boolean;
    text: string;
    reasons: string[];
    estimated_tokens: number;
  }>;
  total_estimated_tokens: number;
  layers: PromptLayerItem[];
  triggered_worldbook: TriggeredWorldbookMeta[];
  hem_count: number;
  ltm_count: number;
  stm_count: number;
  history_turns_included: number;
  messages: Array<{ role: string; content: string }>;
}

export interface CanonLoreSearchResponse {
  available: boolean;
  entities: Array<{
    id: number;
    canonical_name: string;
    entity_type: string;
    era_scope: string;
    era_visibility: string;
    aliases: string[];
    faction: string;
    martial_souls: string[];
    power_profile: string;
    personality_anchor: string;
    description: string;
    mention_count: number;
  }>;
  passages: Array<{
    chunk_id: number;
    book_code: string;
    book_title: string;
    chapter_seq: number;
    chapter_title: string;
    progress_pct: number;
    text: string;
    mentioned_entities: string[];
  }>;
  stats: {
    books: Array<{ code: string; title: string; chapter_count: number; char_count: number }>;
    counts: Record<string, number>;
  } | null;
}

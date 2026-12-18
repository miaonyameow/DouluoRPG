import type { EraType, QualityGrade, SpecialTalentCategory } from "./common.ts";
import type { CharacterCreatePayload } from "./character.ts";

export interface MartialSoulCatalogItem {
  id: string;
  name: string;
  category: string;
  soul_form: string;
  type: string;
  quality_grade: QualityGrade;
  quality_label: string;
  attributes: string[];
  traits: string;
  description: string;
  era_tags: string[];
  notable_users: string[];
  suggested_ring_styles: string;
  ringless_default: boolean;
}

export interface SpecialTalentCatalogItem {
  id: string;
  name: string;
  category: SpecialTalentCategory;
  grade: string;
  source: string;
  desc: string;
}

export interface TimelineCatalogItem {
  event_key: string;
  era: string;
  event_tier: "major" | "minor";
  year: number | null;
  month: number | null;
  season?: string;
  scheduled_time: string;
  title: string;
  location: string;
  key_actors: string[];
  canon_outcome: string;
  divergence_hints?: string;
}

export interface ExpandCharacterResponse {
  character: CharacterCreatePayload;
  summary_card: string;
  opening_pitch: string;
  used_fallback: boolean;
  notes: string;
}

export interface RegenerateOpeningPitchResponse {
  opening_pitch: string;
  used_fallback: boolean;
}

export interface InitialWorldbookEntry {
  layer: "universe" | "era" | "dynamic";
  era_visibility: "public" | "hidden_in_d1_d2" | "secret_truth";
  title: string;
  keywords: string[];
  content: string;
}

export interface InitialHemItem {
  event_date: string;
  location: string;
  summary_text: string;
}

export interface InitialNpcItem {
  name: string;
  identity: string;
  power_desc: string;
  affinity: number;
  relationship: string;
  life_status: "alive" | "injured" | "missing" | "dead";
  known_by_player: boolean;
  personality_anchor: string;
  affinity_monologue: string;
  appearance_state: string;
  notes: string;
}

export interface ParseLoreResponse {
  character: CharacterCreatePayload;
  suggested_save_name: string;
  suggested_location: string;
}

export interface PregameEventUpdate {
  event_key: string;
  title: string;
  status: "canon" | "diverged" | "cancelled";
  actual_outcome: string;
}

export interface PregameButterflyDraft {
  cause: string;
  world_truth: string;
  rumor_text: string;
  known_by_player: boolean;
}

export interface PregameNpcOverride {
  name: string;
  identity: string;
  power_desc: string;
  life_status: "alive" | "injured" | "missing" | "dead";
  relationship: string;
  affinity: number;
  current_location: string;
  notes: string;
  known_by_player: boolean;
}

export interface DeducePregameButterfliesResponse {
  has_butterflies: boolean;
  summary: string;
  event_updates: PregameEventUpdate[];
  butterflies: PregameButterflyDraft[];
  npc_overrides: PregameNpcOverride[];
  mod_state_overrides?: Record<string, Record<string, unknown>>;
  used_fallback: boolean;
}

export interface CharacterCreatorPresetItem {
  id: number;
  name: string;
  era: EraType;
  summary: string;
  payload: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

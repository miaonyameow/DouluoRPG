import type { CotDepthPreset, EraType, NarrativePov, WordCountPreset } from "./common.ts";
import type {
  AvatarConfig, CategorizedInventory, CharacterCreatePayload, CharacterData, CharacterProfile,
  DouluoState, SoulBoneItem, SpecialTalentItem,
} from "./character.ts";
import type {
  InitialHemItem, InitialNpcItem, InitialWorldbookEntry, PregameButterflyDraft,
  PregameEventUpdate, PregameNpcOverride,
} from "./creation.ts";

export interface RumorItem {
  id: string;
  category: "headline" | "rumor" | "gossip";
  title: string;
  content: string;
  location: string;
  date: string;
  source: string;
  is_new: boolean;
  received_date?: string;
}

export interface QuestItem {
  id: string;
  title: string;
  type: "main" | "side";
  status: "active" | "completed" | "failed";
  progress: string;
  desc: string;
}

export interface NearbyLocationItem {
  name: string;
  travel_mode: string;
  eta: string;
  desc: string;
}

export interface FactionDynamicItem {
  counterpart: string;
  stance: string;
  interest: string;
  faction: string;
  summary: string;
  date: string;
  known_by_player: boolean;
}

export interface SaveItem {
  id: number;
  name: string;
  era: EraType;
  current_date: string;
  time_of_day: string;
  season: string;
  weather: string;
  current_location: string;
  scene_summary: string;
  quests: QuestItem[];
  nearby_locations: NearbyLocationItem[];
  faction_dynamics: FactionDynamicItem[];
  rumors: RumorItem[];
  director_intensity: "strong" | "medium" | "sandbox";
  fog_of_war: boolean;
  enable_danmaku: boolean;
  narrative_pov: NarrativePov;
  writing_style: string;
  writing_style_custom: string;
  target_word_count?: WordCountPreset;
  custom_word_min?: number;
  custom_word_max?: number;
  cot_depth?: CotDepthPreset;
  pending_critique_directive?: string;
  divine_watch_enabled?: boolean;
  pregame_backstory?: string;
  opening_pitch: string;
  enabled_mods: string[];
  required_mods?: {id:string;version?:string;state_version:number;error:string}[];
  active_preset_id: number | null;
  current_turn: number;
  updated_at: string;
}

export type InsightKind = "witnessed" | "heard" | "inferred" | "unknown";
export interface NpcMind {
  revision: number;
  goal: string;
  steps: Array<{activity: string; days: number}>;
  elapsed: number;
  ties: Array<{target: string; relation: string; note: string}>;
  knowledge: Array<{kind: InsightKind; fact: string; source: string; date: string; turn: number}>;
}

export interface NpcItem {
  id: number;
  save_id: number;
  name: string;
  identity: string;
  power_desc: string;
  affinity: number;
  relationship: string;
  life_status: string;
  known_by_player: boolean;
  personality_anchor: string;
  affinity_monologue: string;
  relations: Record<string, unknown>[];
  appearance_state: string;
  notes: string;
  is_favorite: boolean;
  favorite_locked: boolean;
  current_location: string;
  current_activity: string;
  activity_updated_at: string;
}

export interface SaveFullState {
  save: SaveItem;
  character: CharacterData;
  npcs: NpcItem[];
}

export interface GMEditState {
  save: SaveItem;
  character: CharacterData;
  revision: number;
}

export interface GMStatePatchPayload {
  expected_revision: number;
  name?: string;
  title?: string;
  long_lore?: string;
  profile?: CharacterProfile;
  avatar_config?: AvatarConfig;
  soul_bones?: SoulBoneItem[];
  special_talents?: SpecialTalentItem[];
  status_tags?: string[];
  enable_douluo?: boolean;
  douluo_state?: DouluoState;
  mod_states?: Record<string, Record<string, unknown>>;
  gold_coins?: number;
  categorized_inventory?: CategorizedInventory;
  current_date?: string;
  time_of_day?: string;
  season?: string;
  weather?: string;
  current_location?: string;
  scene_summary?: string;
}

export interface SaveCreatePayload {
  name: string;
  era: EraType;
  start_year?: number | null;
  current_date?: string;
  season?: string;
  current_location?: string;
  narrative_pov?: NarrativePov;
  writing_style?: string;
  writing_style_custom?: string;
  target_word_count?: WordCountPreset;
  custom_word_min?: number;
  custom_word_max?: number;
  divine_watch_enabled?: boolean;
  pregame_backstory?: string;
  opening_pitch?: string;
  is_awakening_start?: boolean;
  enabled_mods?: string[];
  character?: CharacterCreatePayload;
  initial_worldbook_entries?: InitialWorldbookEntry[];
  initial_hems?: InitialHemItem[];
  initial_npcs?: InitialNpcItem[];
  pregame_event_updates?: PregameEventUpdate[];
  pregame_butterflies?: PregameButterflyDraft[];
  pregame_npc_overrides?: PregameNpcOverride[];
}

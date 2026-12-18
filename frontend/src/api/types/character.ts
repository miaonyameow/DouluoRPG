import type { QualityGrade, RingColorDraft, SoulBoneSlot, SpecialTalentCategory } from "./common.ts";

export interface PixelAppearance {
  enabled?: boolean;
  face: number;
  mantle: number;
  bg: number;
  boot: string;
  charm: string;
  metal: string;
  cape: string;
}

export interface AvatarConfig {
  pixel?: PixelAppearance | null;
  body_type: "masculine" | "feminine" | "neutral";
  skin_tone: string;
  hair_style: string;
  hair_color: string;
  eye_color: string;
  outfit_style: string;
  outfit_primary: string;
  outfit_secondary: string;
  accessory: string;
}

export interface SoulBoneItem {
  slot: SoulBoneSlot;
  name: string;
  age: number;
  source: string;
  skill_name: string;
  skill_desc: string;
}

export interface SoulRing {
  index: number;
  age: number;
  color: RingColorDraft;
  source: string;
  skill_name: string;
  skill_desc: string;
}

export interface MartialSoul {
  name: string;
  type: string;
  quality_grade?: QualityGrade;
  quality_label?: string;
  attributes?: string[];
  traits?: string;
  description?: string;
  ringless: boolean;
  rings: SoulRing[];
  innate_skills: string[];
}

export interface SpecialTalentItem {
  name: string;
  category: SpecialTalentCategory;
  grade: string;
  source: string;
  desc: string;
}

export interface CharacterProfile {
  age: number | null;
  birth_year: number | null;
  gender: string;
  sexual_orientation: string;
  personality: string;
  appearance: string;
  background: string;
  combat_style: string;
  summary_card: string;
}

export interface DouluoState {
  soul_power: number;
  is_bottleneck: boolean;
  rank_title: string;
  innate_soul_power: number;
  current_mp?: number | null;
  max_mp?: number | null;
  cultivation_progress?: number;
  overflow_progress?: number;
  martial_souls: MartialSoul[];
}

export interface SoulToolItem {
  name: string;
  tier: string;
  effect: string;
  cost: string;
}

export interface EquipmentItem {
  name: string;
  grade: string;
  effect: string;
}

export interface ConsumableItem {
  name: string;
  quantity: number;
  desc: string;
}

export interface TokenItem {
  name: string;
  origin: string;
  desc: string;
}

export interface CategorizedInventory {
  soul_tools: SoulToolItem[];
  equipment: EquipmentItem[];
  consumables: ConsumableItem[];
  tokens: TokenItem[];
}

export interface CharacterCreatePayload {
  name: string;
  title: string;
  long_lore: string;
  profile?: CharacterProfile;
  avatar_config?: AvatarConfig;
  soul_bones?: SoulBoneItem[];
  special_talents?: SpecialTalentItem[];
  status_tags: string[];
  enable_douluo: boolean;
  douluo_state: DouluoState;
  mod_states?: Record<string, Record<string, unknown>>;
  gold_coins: number;
  categorized_inventory: CategorizedInventory;
}

export interface CharacterData extends CharacterCreatePayload {
  id: number;
  save_id: number;
}

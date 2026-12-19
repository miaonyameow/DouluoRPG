import type { NarrativePov } from "./common.ts";
import type { SaveFullState } from "./saves.ts";

export interface DouluoBindingConfig {
  enable_douluo: boolean;
  locks_martial_souls: boolean;
  hide_martial_soul_picker: boolean;
  allow_no_martial_soul: boolean;
  default_soul_power: number | null;
  default_innate_soul_power: number | null;
}

export interface ModManifest {
  options?: { rules?:import("../../mods/RulesPanel").RuleSet; souls?:import("./character.ts").MartialSoul[]; origins?:Record<string,string>[] };
  ui?: boolean;
  css?: boolean;
  revision?: string;
  kind?: string;
  requires?: Record<string,string>;
  capabilities: string[];
  state_version: number;
  id: string;
  name: string;
  short_name: string;
  version: string;
  author: string;
  category: string;
  category_label?: string;
  era_scope?: string[];
  icon: string;
  accent_color: string;
  description: string;
  features: string[];
  tags: string[];
  conflicts_with: string[];
  soft_conflicts_with?: string[];
  conflict_notes?: Record<string, string>;
  douluo_binding?: DouluoBindingConfig;
  recommended_pov: NarrativePov | null;
  recommended_writing_style: string | null;
  has_special_ui: boolean;
  special_ui_title: string;
  default_state: Record<string, unknown>;
}

export interface ModActionResponse extends SaveFullState {
  warnings: string[];
}

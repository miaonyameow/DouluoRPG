import type { FactionDynamicItem, NpcItem, RumorItem } from "./saves.ts";

export interface WorldPulseResponse {
  updated_npcs: NpcItem[];
  rumors: RumorItem[];
  new_rumors_count: number;
  used_fallback: boolean;
  summary: string;
}

export type WorldEventStatus = "pending" | "canon" | "diverged" | "cancelled";
export type ArcBeatStatus = "todo" | "active" | "done" | "revised";

export interface WorldEventItem {
  id: number;
  save_id: number;
  era: string;
  event_key?: string;
  event_tier?: "major" | "minor";
  event_year?: number | null;
  event_month?: number | null;
  parent_event_key?: string;
  location?: string;
  title: string;
  scheduled_time: string;
  key_actors: string[];
  prerequisites: string[];
  canon_outcome: string;
  status: WorldEventStatus;
  actual_outcome: string;
  dependencies: string[];
  dependency_state: "ready" | "waiting" | "disrupted" | "resolved";
  dependency_reason: string;
}

export interface ButterflyLogItem {
  rumor_in_transit: boolean;
  id: number;
  save_id: number;
  trigger_turn: number;
  cause: string;
  world_truth: string;
  rumor_text: string;
  known_by_player: boolean;
  created_at: string;
}

export interface UpcomingForecastItem {
  id: number;
  save_id: number;
  expected_date: string;
  location: string;
  title: string;
  spoiler_detail: string;
  revealed: boolean;
  created_at: string;
}

export interface ArcBeatItem {
  beat: string;
  status: ArcBeatStatus;
}

export interface DirectorOutlineItem {
  save_id: number;
  player_goal: string;
  current_arc_title: string;
  arc_beats: ArcBeatItem[];
  long_term_threads: string[];
  last_director_cue: string;
  stagnation_counter: number;
  updated_at: string;
}

export interface DivineWatchLogItem {
  id: string;
  date: string;
  turn: number;
  turn_range?: string;
  is_consolidated?: boolean;
  deviation_delta: number;
  tier_label: string;
  tang_san_thought: string;
  intervention_action: string;
  player_omen: string;
  revealed: boolean;
}

export interface DivineWatchState {
  enabled: boolean;
  deviation_score: number;
  tier: number;
  tier_label: string;
  active_agents: string[];
  last_check_date: string;
  last_check_turn: number;
  narrator_directive: string;
  shielded_by_truesight: boolean;
  logs: DivineWatchLogItem[];
}

export interface DirectorStateResponse {
  save_id: number;
  era: string;
  current_date: string;
  director_intensity: "strong" | "medium" | "sandbox";
  fog_of_war: boolean;
  outline: DirectorOutlineItem;
  world_events: WorldEventItem[];
  butterfly_logs: ButterflyLogItem[];
  upcoming_forecasts: UpcomingForecastItem[];
  faction_dynamics: FactionDynamicItem[];
  divine_watch?: DivineWatchState | null;
}

export interface DirectorUpdatePayload {
  player_goal?: string;
  current_arc_title?: string;
  arc_beats?: ArcBeatItem[];
  long_term_threads?: string[];
  last_director_cue?: string;
  director_intensity?: "strong" | "medium" | "sandbox";
  fog_of_war?: boolean;
  divine_watch_enabled?: boolean;
  regenerate_outline?: boolean;
}

export interface WorldTickPayload {
  focus_event_id?: number;
  advance_days?: number;
  activity_desc?: string;
  major_event_note?: string;
  trigger_reason?: "player_manual" | "time_elapsed" | "major_intervention";
}

export interface WorldTickResponse {
  new_date: string;
  summary: string;
  used_fallback: boolean;
  cultivation_report?: string;
  updated_events: WorldEventItem[];
  new_butterflies: ButterflyLogItem[];
  new_forecasts: UpcomingForecastItem[];
  npc_movement_count: number;
  npc_movements: Array<{ name: string; life_status: string | null; note: string }>;
  faction_dynamics: FactionDynamicItem[];
  director_cue: string;
  state: DirectorStateResponse;
}

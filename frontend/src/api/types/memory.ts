export type MemoryType = "STM" | "LTM" | "HEM";

export type MemorySource = Pick<MemoryItem, 'start_turn' | 'end_turn' | 'event_date' | 'location' | 'summary_text'>;

export interface EventInfo {
  title: string;
  people: string[];
  known_by: string[];
  important: boolean;
  pending: boolean;
  consequence: string;
  always: boolean;
  resolved?: boolean;
}

export interface MemoryItem {
  event?: EventInfo;
  has_sources?: boolean;
  id: number;
  save_id: number;
  start_turn: number;
  end_turn: number;
  memory_type: MemoryType;
  event_date: string;
  location: string;
  summary_text: string;
  updated_at: string;
}

export interface MemoryCompactResponse {
  compacted: boolean;
  compacted_stm_count: number;
  created_ltm: MemoryItem | null;
  remaining_stm_count: number;
  detail: string;
}

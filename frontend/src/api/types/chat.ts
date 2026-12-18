import type { CritiqueMode } from "./common.ts";
import type { CharacterData } from "./character.ts";
import type { NpcItem, SaveItem } from "./saves.ts";
import type { MemoryType } from "./memory.ts";
import type { WorldbookLayer, WorldbookVisibility } from "./worldbook.ts";

export interface DanmakuComment {
  user: string;
  text: string;
  color: string;
}

export interface DanmakuBundle {
  room_title: string;
  highlight_tag: string;
  comments: DanmakuComment[];
}

export interface RollbackResponse {
  restored_turn: number;
  deleted_messages: number;
  deleted_memories: number;
  regenerated_user_text: string | null;
  save: SaveItem;
  character: CharacterData;
  npcs: NpcItem[];
  messages: MessageItem[];
}

export interface TurnDanmakuResponse {
  message_id: number;
  danmaku: DanmakuBundle;
}

export interface MessageItem {
  favorite_text?: string;
  journal?: string[];
  id: number;
  save_id: number;
  turn_index: number;
  role: "user" | "assistant";
  content: string;
  choices: string[];
  state_status: "pending" | "done" | "failed";
  has_snapshot?: boolean;
  can_rewrite?: boolean;
  cot_log: string;
  cot_length?: number;
  danmaku: DanmakuBundle | null;
  created_at: string;
}

export type NarrationRequest =
  | { content: string; ooc_directive: string }
  | { opening_pitch: string; ooc_directive: string }
  | CritiqueApplyRequest;

export interface StreamEvent {
  notices?: string[];
  type: "start" | "status" | "delta" | "done" | "error";
  stage?: "connecting" | "thinking" | "turn_check" | "writing";
  detail?: string;
  turn_index?: number;
  user_message_id?: number;
  assistant_message_id?: number;
  content?: string;
  cot_log?: string;
  state_status?: "pending" | "done" | "failed";
  message?: string;
}

export interface TurnSettleResponse {
  journal?: string[];
  message_id: number;
  state_status: "done" | "failed";
  choices: string[];
  warnings: string[];
  stm_compacted: boolean;
  error: string | null;
  save: SaveItem;
  character: CharacterData;
  npcs: NpcItem[];
}

export interface CritiqueMemoryPatch {
  action: "update" | "create" | "delete";
  memory_id: number | null;
  memory_type: MemoryType;
  event_date: string;
  location: string;
  summary_text: string;
  reason: string;
}

export interface CritiqueWorldbookPatch {
  action: "update" | "create";
  entry_id: number | null;
  layer: WorldbookLayer;
  era_visibility: WorldbookVisibility;
  title: string;
  keywords: string[];
  content: string;
  priority: number;
  reason: string;
}

export interface CritiqueCharacterPatch {
  summary_note: string;
  status_tags_add: string[];
  status_tags_remove: string[];
  long_lore_append: string;
}

export interface CritiqueNpcPatch {
  name: string;
  identity: string | null;
  power_desc: string | null;
  relationship: string | null;
  life_status: "alive" | "injured" | "missing" | "dead" | null;
  notes_append: string;
  reason: string;
}

export interface CritiqueAnalyzeResponse {
  message_id: number;
  turn_index: number;
  mode: CritiqueMode;
  diagnosis: string;
  rewrite_directive: string;
  memory_patches: CritiqueMemoryPatch[];
  worldbook_patches: CritiqueWorldbookPatch[];
  character_patch: CritiqueCharacterPatch | null;
  npc_patches: CritiqueNpcPatch[];
  used_fallback: boolean;
}

export interface CritiqueApplyRequest {
  fate_reroll?: boolean;
  message_id: number;
  mode: CritiqueMode;
  rewrite_directive: string;
  memory_patches: CritiqueMemoryPatch[];
  worldbook_patches: CritiqueWorldbookPatch[];
  character_patch: CritiqueCharacterPatch | null;
  npc_patches: CritiqueNpcPatch[];
}

export interface CritiqueApplyResponse {
  applied_summary: string[];
  mode: CritiqueMode;
  needs_rewrite: boolean;
  is_opening_rewrite: boolean;
  rewrite_user_text: string | null;
  rewrite_ooc_directive: string;
  save: SaveItem;
  character: CharacterData;
  npcs: NpcItem[];
  messages: MessageItem[];
}

import { request, requestJson } from "../http.ts";
import type {
  AvatarConfig, CotDepthPreset, GMEditState, GMStatePatchPayload, InsightKind, NarrativePov,
  NpcItem, NpcMind, SaveCreatePayload, SaveFullState, SaveItem, WordCountPreset,
} from "../types/index.ts";

export type PendingJob = {
  save_id: number;
  message_id: number;
  turn: number;
  stage: "compact" | "pulse" | "tick" | "snapshot";
};

export const savesApi = {
  exportSave: async (id: number) => (await request("/api/campaigns/" + id + "/export")).blob(),
  importSave: async (file: File) => {
    if (file.size > 64 * 1024 * 1024) throw new Error("备份文件不能超过 64 MiB");
    return requestJson<SaveItem>("/api/campaigns/import", { method: "POST", body: file });
  },
  pendingJobs: () => requestJson<PendingJob[]>("/api/campaigns/pending"),
  resumeJob: (job: PendingJob) => requestJson<{ warnings: string[] }>(
    "/api/campaigns/" + job.save_id + "/resume/" + job.message_id, { method: "POST" }
  ),

  listSaves: () => requestJson<SaveItem[]>("/api/saves"),

  getSaveState: (saveId: number) => requestJson<SaveFullState>(`/api/saves/${saveId}/state`),

  createSave: (payload: SaveCreatePayload) =>
    requestJson<SaveItem>("/api/saves", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteSave: (saveId: number) =>
    requestJson<void>(`/api/saves/${saveId}`, {
      method: "DELETE",
    }),

  updateAvatar: (saveId: number, avatar: AvatarConfig) =>
    requestJson<AvatarConfig>(`/api/saves/${saveId}/avatar`, {
      method: "PATCH",
      body: JSON.stringify(avatar),
    }),

  getGmState: (saveId: number) => requestJson<GMEditState>(`/api/saves/${saveId}/gm-state`),

  gmPatchState: (saveId: number, patch: GMStatePatchPayload) =>
    requestJson<SaveFullState>(`/api/saves/${saveId}/gm-state`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),

  patchSaveSettings: (
    saveId: number,
    payload: {
      enable_danmaku?: boolean;
      fog_of_war?: boolean;
      director_intensity?: "strong" | "medium" | "sandbox";
      narrative_pov?: NarrativePov;
      writing_style?: string;
      writing_style_custom?: string;
      target_word_count?: WordCountPreset;
      custom_word_min?: number;
      custom_word_max?: number;
      cot_depth?: CotDepthPreset;
      divine_watch_enabled?: boolean;
    },
  ) =>
    requestJson<SaveItem>(`/api/saves/${saveId}/settings`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  getNpcMind: (id: number, npc: number) =>
    requestJson<NpcMind>("/api/saves/" + id + "/npcs/" + npc + "/mind"),

  editNpcMind: (id: number, npc: number, edit: Pick<NpcMind, "goal" | "steps" | "revision"> &
    { fact?: string; kind?: InsightKind; forget?: number }) =>
    requestJson<NpcMind>("/api/saves/" + id + "/npcs/" + npc + "/mind", {
      method: "PUT", body: JSON.stringify(edit),
    }),

  toggleNpcFavorite: (saveId: number, npcId: number, is_favorite: boolean) =>
    requestJson<NpcItem>(`/api/saves/${saveId}/npcs/${npcId}/favorite`, {
      method: "PATCH",
      body: JSON.stringify({ is_favorite }),
    }),

  deleteQuest: (saveId: number, questKey: string) =>
    requestJson<SaveItem>(`/api/saves/${saveId}/quests/${encodeURIComponent(questKey)}`, {
      method: "DELETE",
    }),

  markRumorsRead: (saveId: number) =>
    requestJson<SaveItem>(`/api/saves/${saveId}/rumors/read`, {
      method: "POST",
    }),
};

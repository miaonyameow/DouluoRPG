import { requestJson } from "../http.ts";
import type {
  EventInfo, MemoryCompactResponse, MemoryItem, MemorySource, MemoryType,
} from "../types/index.ts";

export const memoryApi = {
  getMemorySources: (saveId: number, memoryId: number) =>
    requestJson<MemorySource[]>("/api/saves/" + saveId + "/memories/" + memoryId + "/sources"),

  listMemories: (saveId: number, memoryType?: MemoryType) => {
    const qs = memoryType ? `?memory_type=${memoryType}` : "";
    return requestJson<MemoryItem[]>(`/api/saves/${saveId}/memories${qs}`);
  },

  createMemory: (
    saveId: number,
    payload: {
      memory_type: MemoryType;
      event?: Partial<EventInfo>;
      start_turn?: number;
      end_turn?: number;
      event_date?: string;
      location?: string;
      summary_text: string;
    },
  ) =>
    requestJson<MemoryItem>(`/api/saves/${saveId}/memories`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateMemory: (
    saveId: number,
    memoryId: number,
    payload: {
      memory_type?: MemoryType;
      event?: Partial<EventInfo>;
      event_date?: string;
      location?: string;
      summary_text?: string;
    },
  ) =>
    requestJson<MemoryItem>(`/api/saves/${saveId}/memories/${memoryId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteMemory: (saveId: number, memoryId: number) =>
    requestJson<void>(`/api/saves/${saveId}/memories/${memoryId}`, {
      method: "DELETE",
    }),

  compactMemories: (saveId: number, force = false) =>
    requestJson<MemoryCompactResponse>(
      `/api/saves/${saveId}/memories/compact?force=${force ? "true" : "false"}`,
      { method: "POST" },
    ),
};

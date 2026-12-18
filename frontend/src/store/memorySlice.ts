import type { GameSlice } from "./types.ts";
import { api } from "../api/client.ts";
import type { EventInfo, MemoryItem, MemoryType } from "../api/client.ts";

export interface MemorySlice {
  memories: MemoryItem[];
  refreshMemories: () => Promise<void>;
  addMemory: (payload: {
    memory_type: MemoryType;
    event?: Partial<EventInfo>;
    event_date?: string;
    location?: string;
    summary_text: string;
  }) => Promise<void>;
  editMemory: (
    memoryId: number,
    payload: {
      memory_type?: MemoryType;
      event?: Partial<EventInfo>;
      event_date?: string;
      location?: string;
      summary_text?: string;
    },
  ) => Promise<void>;
  removeMemory: (memoryId: number) => Promise<void>;
  compactStmMemories: (force?: boolean) => Promise<string>;
}

export const createMemorySlice: GameSlice<MemorySlice> = (set, get, session) => ({
  memories: [],

  refreshMemories: async () => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    const memories = await api.listMemories(saveId);
    if (active()) set({ memories });
  },

  addMemory: async (payload) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    await api.createMemory(saveId, payload);
    if (active()) await get().refreshMemories();
  },

  editMemory: async (memoryId, payload) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    await api.updateMemory(saveId, memoryId, payload);
    if (active()) await get().refreshMemories();
  },

  removeMemory: async (memoryId) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    await api.deleteMemory(saveId, memoryId);
    if (active()) await get().refreshMemories();
  },

  compactStmMemories: async (force = false) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return "未选择存档";
    const res = await api.compactMemories(saveId, force);
    if (active()) await get().refreshMemories();
    return res.detail;
  },
});

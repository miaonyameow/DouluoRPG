import { bootstrapInterfaces } from "../mods/bootstrap.ts";
import type { GameSlice } from "./types.ts";
import { api } from "../api/client.ts";
import type { MessageItem, SaveCreatePayload, SaveItem } from "../api/client.ts";

export interface SavesSlice {
  recapTurn: number;
  favoritesVersion: number;
  favorite: (sid: number,id: number,text: string) => Promise<void>;
  saves: SaveItem[];
  currentSaveId: number | null;
  isLoading: boolean;
  hasOlder: boolean;
  loadingOlder: boolean;
  initApp: () => Promise<void>;
  selectSave: (saveId: number) => Promise<void>;
  loadOlder: () => Promise<void>;
  hydrateLog: (message: MessageItem) => Promise<MessageItem | undefined>;
  createNewSave: (payload: SaveCreatePayload & {
    current_location: string;
    auto_generate_opening?: boolean;
  }) => Promise<void>;
  importSave: (file: File) => Promise<void>;
  removeSave: (saveId: number) => Promise<void>;
}

export const createSavesSlice: GameSlice<SavesSlice> = (set, get, session) => ({
  recapTurn: 0,
  favoritesVersion: 0,
  favorite: async (sid,id,text) => {
    const result = await api.favorite(sid,id,text);
    if (get().currentSaveId !== sid) return;
    set(state=>({favoritesVersion: state.favoritesVersion+1,
      messages: state.messages.map(m=>m.id===id ? {...m,...result} : m)}));
  },
  saves: [],
  currentSaveId: null,
  isLoading: false,
  hasOlder: false,
  loadingOlder: false,

  initApp: async () => {
    set({ isLoading: true, error: null });
    try {
      const [profiles, saves, stylesRes, availableMods] = await Promise.all([
        api.getApiProfiles(),
        api.listSaves(),
        api.getWritingStylesCatalog().catch(() => ({ items: [] })),
        api.listMods().catch(() => []),
      ]);
      await bootstrapInterfaces(availableMods);
      set({ profiles, saves, writingStyles: stylesRes.items, availableMods });

      if (saves.length > 0) {
        await get().selectSave(saves[0].id);
      } else {
        set({ currentSaveId:null });
      }
    } catch (err) {
      set({ error: err instanceof Error ? err.message : "连接后端失败，请确认 FastAPI 服务已启动" });
    } finally {
      set({ isLoading: false });
    }
  },

  selectSave: async (saveId: number) => {
    const request = ++session.selection;
    const switching = saveId !== get().currentSaveId;
    if (switching) {
      set({
        ...session.end(),
        currentSaveId: saveId, character: null, messages: [], memories: [], npcs: [],
            });
    }
    set({ isLoading: true, loadingOlder: false, error: null, settleWarnings: [] });
    try {
      const [fullState, page, memories, directorState] = await Promise.all([
        api.getSaveState(saveId),
        api.getMessagePage(saveId),
        api.listMemories(saveId),
        api.getDirectorState(saveId),
      ]);
      if (request !== session.selection || get().currentSaveId !== saveId) return;
      set((state) => ({
        recapTurn: switching && fullState.save.current_turn >= 3 ? fullState.save.current_turn : 0,
        character: fullState.character,
        npcs: fullState.npcs,
        messages: page.messages,
        hasOlder: page.has_more,
        memories,
        directorState,
        saves: state.saves.map((s) => (s.id === saveId ? fullState.save : s)),
      }));
    } catch (err) {
      if (request === session.selection) set({ error: err instanceof Error ? err.message : "读取存档状态失败" });
    } finally {
      if (request === session.selection) set({ isLoading: false });
    }
  },

  loadOlder: async () => {
    const { currentSaveId: id, messages, hasOlder, loadingOlder, isLoading } = get();
    const before = messages[0]?.id;
    if (!id || !before || !hasOlder || loadingOlder || isLoading) return;
    const request = session.selection;
    set({ loadingOlder: true });
    try {
      const page = await api.getMessagePage(id, 32, before);
      if (request !== session.selection || get().currentSaveId !== id || before !== get().messages[0]?.id) return;
      set((s) => ({ messages: [...page.messages, ...s.messages], hasOlder: page.has_more }));
    } catch (err) {
      if (request === session.selection) set({ error: err instanceof Error ? err.message : "读取旧对话失败" });
    } finally {
      if (request === session.selection) set({ loadingOlder: false });
    }
  },

  hydrateLog: async (message) => {
    if (!message.cot_length || message.cot_log) return message;
    const request = session.selection;
    try {
      const detail = await api.getMessage(message.save_id, message.id);
      if (request !== session.selection || get().currentSaveId !== message.save_id) return;
      const current = get().messages.find((m) => m.id === message.id);
      if (!current || current.cot_log) return current;
      const hydrated = { ...current, cot_log: detail.cot_log };
      set((s) => ({ messages: s.messages.map((m) => m.id === message.id ? hydrated : m) }));
      return hydrated;
    } catch (err) {
      if (request === session.selection) set({ error: err instanceof Error ? err.message : "读取日志失败" });
    }
  },

  createNewSave: async (payload) => {
    set({ error: null });
    const { auto_generate_opening, ...apiPayload } = payload;
    const created = await api.createSave(apiPayload);
    set((state) => ({
      saves: [created, ...state.saves],
    }));
    await get().selectSave(created.id);
    if (auto_generate_opening && get().currentSaveId === created.id && get().character) {
      // Automatically stream Turn #1 opening narrative right after entering the newly created save
      void get().generateOpening(created.opening_pitch);
    }
  },

  importSave: async (file) => {
    const selection = session.selection;
    const copy = await api.importSave(file);
    set((state) => ({ saves: [copy, ...state.saves.filter((save) => save.id !== copy.id)] }));
    if (session.selection === selection) await get().selectSave(copy.id);
  },

  removeSave: async (saveId: number) => {
    set({ error: null });
    await api.deleteSave(saveId);
    const remaining = get().saves.filter((s) => s.id !== saveId);
    set({ saves: remaining });
    if (get().currentSaveId === saveId) {
      if (remaining.length > 0) {
        await get().selectSave(remaining[0].id);
      } else {
        session.selection++;
        set({
          ...session.end(),
                                                                });
      }
    }
  },
});

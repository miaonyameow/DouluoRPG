import type { GameSlice } from "./types.ts";
import { api } from "../api/client.ts";
import type { ModManifest } from "../api/client.ts";

export interface ModsSlice {
  availableMods: ModManifest[];
  activeModModalId: string | null;
  openModModal: (modId: string | null) => void;
  enableModForCurrentSave: (
    modId: string,
    options?: { initial_state?: Record<string, unknown>; apply_recommended_settings?: boolean },
  ) => Promise<void>;
  disableModForCurrentSave: (modId: string) => Promise<void>;
  runModAction: (modId: string, action: string, payload?: Record<string, unknown>, reportFailure?: boolean) => Promise<void>;
  updateModState: (modId: string, state: Record<string, unknown>) => Promise<void>;
}

export const createModsSlice: GameSlice<ModsSlice> = (set, get, session) => ({
  availableMods: [],
  activeModModalId: null,

  openModModal: (modId) => set({ activeModModalId: modId }),

  enableModForCurrentSave: async (modId, options) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    const res = await api.enableMod(saveId, modId, options);
    if (!active()) return;
    set((state) => ({
      character: res.character,
      npcs: res.npcs,
      saves: state.saves.map((s) => (s.id === saveId ? res.save : s)),
      settleWarnings: res.warnings.length > 0 ? res.warnings : state.settleWarnings,
        }));
  },

  disableModForCurrentSave: async (modId) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    const res = await api.disableMod(saveId, modId);
    if (!active()) return;
    set((state) => ({
      character: res.character,
      npcs: res.npcs,
      saves: state.saves.map((s) => (s.id === saveId ? res.save : s)),
      activeModModalId: state.activeModModalId === modId ? null : state.activeModModalId,
      settleWarnings: res.warnings.length > 0 ? res.warnings : state.settleWarnings,
        }));
  },

  runModAction: async (modId, action, payload = {}, reportFailure = false) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    try {
      const res = await api.runModAction(saveId, modId, action, payload);
      if (!active()) return;
      set((state) => ({
        character: res.character,
        npcs: res.npcs,
        saves: state.saves.map((s) => (s.id === saveId ? res.save : s)),
        settleWarnings: res.warnings.length > 0 ? res.warnings : state.settleWarnings,
            }));
    } catch (err) {
      if (!active()) return;
      if (reportFailure) throw err;
      set({ error: err instanceof Error ? err.message : "执行 MOD 动作失败" });
    }
  },

  updateModState: async (modId, nextState) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    const updated = await api.updateModState(saveId, modId, nextState);
    if (!active()) return;
    set((state) => ({
      character: updated.character,
      npcs: updated.npcs,
      saves: state.saves.map((s) => (s.id === saveId ? updated.save : s)),
        }));
  },
});

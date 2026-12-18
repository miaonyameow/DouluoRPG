import type { GameSlice } from "./types.ts";
import { api } from "../api/client.ts";
import type {
  DirectorStateResponse, DirectorUpdatePayload, WorldPulseResponse, WorldTickPayload,
  WorldTickResponse,
} from "../api/client.ts";

export interface DirectorSlice {
  directorState: DirectorStateResponse | null;
  isWorldTicking: boolean;
  isPulsing: boolean;
  setDivineWatchEnabled: (enabled: boolean) => Promise<void>;
  checkDivineWatch: () => Promise<void>;
  consolidateDivineWatch: () => Promise<void>;
  revealDivineWatchLog: (logId: string) => Promise<void>;
  deleteDivineWatchLog: (logId: string) => Promise<void>;
  triggerWorldPulse: () => Promise<WorldPulseResponse | null>;
  refreshDirector: () => Promise<void>;
  saveDirectorConfig: (payload: DirectorUpdatePayload) => Promise<DirectorStateResponse | null>;
  triggerWorldTick: (payload: WorldTickPayload) => Promise<WorldTickResponse | null>;
  revealForecast: (forecastId: number) => Promise<void>;
  revealButterfly: (butterflyId: number) => Promise<void>;
}

export const createDirectorSlice: GameSlice<DirectorSlice> = (set, get, session) => ({
  directorState: null,
  isWorldTicking: false,
  isPulsing: false,

  setDivineWatchEnabled: async (enabled: boolean) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    try {
      const updated = await api.patchSaveSettings(saveId, { divine_watch_enabled: enabled });
      if (!active()) return;
      const freshDirector = await api.getDirectorState(saveId).catch(() => get().directorState);
      if (!active()) return;
      set((state) => ({
        saves: state.saves.map((s) => (s.id === saveId ? updated : s)),
        directorState: freshDirector,
      }));
    } catch (err) {
      if (active()) set({ error: err instanceof Error ? err.message : "更新神界监视开关失败" });
    }
  },

  checkDivineWatch: async () => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    const updated = await api.checkDivineWatch(saveId);
    if (active()) set({ directorState: updated });
  },

  consolidateDivineWatch: async () => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    const updated = await api.consolidateDivineWatch(saveId);
    if (active()) set({ directorState: updated });
  },

  revealDivineWatchLog: async (logId: string) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    const updated = await api.revealDivineWatchLog(saveId, logId);
    if (active()) set({ directorState: updated });
  },

  deleteDivineWatchLog: async (logId: string) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    const updated = await api.deleteDivineWatchLog(saveId, logId);
    if (active()) set({ directorState: updated });
  },

  triggerWorldPulse: async () => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId || get().isPulsing || get().isWorldTicking || get().isStreaming || get().isSettling || get().isRollingBack) return null;
    set({ isPulsing: true, error: null });
    try {
      const res = await api.runWorldPulse(saveId);
      const fullState = await api.getSaveState(saveId);
      if (!active()) return null;
      set((state) => ({
        npcs: fullState.npcs,
        saves: state.saves.map((s) => (s.id === saveId ? fullState.save : s)),
        settleWarnings: res.summary ? [res.summary] : state.settleWarnings,
      }));
      return res;
    } catch (err) {
      if (active()) set({ error: err instanceof Error ? `刷新风闻与人物行踪失败：${err.message}` : "刷新失败" });
      return null;
    } finally {
      if (active()) set({ isPulsing: false });
    }
  },

  refreshDirector: async () => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    const request = ++session.directorRefresh;
    const previous = get().directorState;
    try {
      const directorState = await api.getDirectorState(saveId);
      if (active() && request === session.directorRefresh && get().directorState === previous) {
        set({ directorState });
      }
    } catch (err) {
      if (active() && request === session.directorRefresh && get().directorState === previous) {
        set({ error: err instanceof Error ? err.message : "刷新导演数据失败" });
      }
    }
  },

  saveDirectorConfig: async (payload) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return null;
    const updated = await api.updateDirectorState(saveId, payload);
    const memories = await api.listMemories(saveId);
    if (!active()) return null;
    set((state) => ({
      memories,
      directorState: updated,
      saves: state.saves.map((s) =>
        s.id === saveId
          ? {
              ...s,
              director_intensity: updated.director_intensity,
              fog_of_war: updated.fog_of_war,
            }
          : s,
      ),
    }));
    return updated;
  },

  triggerWorldTick: async (payload) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId || get().isPulsing || get().isWorldTicking || get().isStreaming || get().isSettling || get().isRollingBack) return null;
    set({ isWorldTicking: true, error: null });
    try {
      const res = await api.runWorldTick(saveId, payload);
      const [fullState, freshMemories] = await Promise.all([
        api.getSaveState(saveId),
        api.listMemories(saveId),
      ]);
      if (!active()) return null;
      set((state) => ({
        directorState: res.state,
        character: fullState.character,
        npcs: fullState.npcs,
        memories: freshMemories,
        saves: state.saves.map((s) => (s.id === saveId ? fullState.save : s)),
        settleWarnings: [res.summary],
      }));
      return res;
    } catch (err) {
      if (active()) set({ error: err instanceof Error ? `世界推演失败：${err.message}` : "世界推演失败" });
      return null;
    } finally {
      if (active()) set({ isWorldTicking: false });
    }
  },

  revealForecast: async (forecastId: number) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    const revealed = await api.revealForecast(saveId, forecastId);
    if (!active()) return;
    set((state) => ({
      directorState: state.directorState
        ? {
            ...state.directorState,
            upcoming_forecasts: state.directorState.upcoming_forecasts.map((f) =>
              f.id === forecastId ? revealed : f,
            ),
          }
        : null,
    }));
  },

  revealButterfly: async (butterflyId: number) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    const revealed = await api.revealButterfly(saveId, butterflyId);
    const memories = await api.listMemories(saveId);
    if (!active()) return;
    set((state) => ({
      memories,
      directorState: state.directorState
        ? {
            ...state.directorState,
            butterfly_logs: state.directorState.butterfly_logs.map((b) =>
              b.id === butterflyId ? revealed : b,
            ),
          }
        : null,
    }));
  },
});

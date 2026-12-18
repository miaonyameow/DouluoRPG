import type { GameSlice } from "./types.ts";
import { api } from "../api/client.ts";
import type {
  ApiProfileItem, CotDepthPreset, NarrativePov, WordCountPreset, WritingStylePresetItem,
} from "../api/client.ts";

export interface SettingsSlice {
  profiles: ApiProfileItem[];
  writingStyles: WritingStylePresetItem[];
  saveProfiles: (profiles: ApiProfileItem[]) => Promise<void>;
  toggleDanmaku: () => Promise<void>;
  setNarrativePov: (pov: NarrativePov) => Promise<void>;
  setWritingStyle: (styleId: string, customOverride?: string) => Promise<void>;
  setWordCountSettings: (preset: WordCountPreset, customMin?: number, customMax?: number) => Promise<void>;
  setCotDepth: (depth: CotDepthPreset) => Promise<void>;
}

export const createSettingsSlice: GameSlice<SettingsSlice> = (set, get, session) => ({
  profiles: [],
  writingStyles: [],

  saveProfiles: async (profiles) => {
    const updated = await api.updateApiProfiles(profiles);
    set({ profiles: updated, error: null });
  },

  toggleDanmaku: async () => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    const current = get().saves.find((s) => s.id === saveId);
    if (!current) return;
    try {
      const updated = await api.patchSaveSettings(saveId, {
        enable_danmaku: !current.enable_danmaku,
      });
      if (!active()) return;
      set((state) => ({
        saves: state.saves.map((s) => (s.id === saveId ? updated : s)),
      }));
    } catch (err) {
      if (active()) set({ error: err instanceof Error ? err.message : "切换弹幕开关失败" });
    }
  },

  setNarrativePov: async (pov: NarrativePov) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    try {
      const updated = await api.patchSaveSettings(saveId, { narrative_pov: pov });
      if (!active()) return;
      set((state) => ({
        saves: state.saves.map((s) => (s.id === saveId ? updated : s)),
      }));
    } catch (err) {
      if (active()) set({ error: err instanceof Error ? err.message : "切换人称失败" });
    }
  },

  setWritingStyle: async (styleId: string, customOverride?: string) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    try {
      const payload: { writing_style: string; writing_style_custom?: string } = {
        writing_style: styleId,
      };
      if (customOverride !== undefined) payload.writing_style_custom = customOverride;
      const updated = await api.patchSaveSettings(saveId, payload);
      if (!active()) return;
      set((state) => ({
        saves: state.saves.map((s) => (s.id === saveId ? updated : s)),
      }));
    } catch (err) {
      if (active()) set({ error: err instanceof Error ? err.message : "切换文风预设失败" });
    }
  },

  setWordCountSettings: async (preset: WordCountPreset, customMin?: number, customMax?: number) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    try {
      const updated = await api.patchSaveSettings(saveId, {
        target_word_count: preset,
        ...(customMin != null ? { custom_word_min: customMin } : {}),
        ...(customMax != null ? { custom_word_max: customMax } : {}),
      });
      if (!active()) return;
      set((state) => ({
        saves: state.saves.map((s) => (s.id === saveId ? updated : s)),
      }));
    } catch (err) {
      if (active()) set({ error: err instanceof Error ? err.message : "更新正文字数设置失败" });
    }
  },

  setCotDepth: async (depth: CotDepthPreset) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    try {
      const updated = await api.patchSaveSettings(saveId, { cot_depth: depth });
      if (!active()) return;
      set((state) => ({
        saves: state.saves.map((s) => (s.id === saveId ? updated : s)),
      }));
    } catch (err) {
      if (active()) set({ error: err instanceof Error ? err.message : "更新写作思维链深度失败" });
    }
  },
});

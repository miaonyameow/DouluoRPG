import type { GameSlice } from "./types.ts";
import { api } from "../api/client.ts";
import type { AvatarConfig, CharacterData, GMStatePatchPayload, NpcItem } from "../api/client.ts";

export interface CharacterSlice {
  character: CharacterData | null;
  npcs: NpcItem[];
  toggleNpcFavorite: (npcId: number, isFavorite: boolean) => Promise<void>;
  removeQuest: (questKey: string) => Promise<void>;
  markRumorsRead: () => Promise<void>;
  updateAvatar: (saveId: number, avatar: AvatarConfig) => Promise<void>;
  applyGmPatch: (saveId: number, patch: GMStatePatchPayload) => Promise<void>;
}

export const createCharacterSlice: GameSlice<CharacterSlice> = (set, get, session) => ({
  character: null,
  npcs: [],

  toggleNpcFavorite: async (npcId: number, isFavorite: boolean) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    try {
      const updated = await api.toggleNpcFavorite(saveId, npcId, isFavorite);
      if (!active()) return;
      set((state) => ({
        npcs: state.npcs
          .map((n) => (n.id === npcId ? updated : n))
          .sort((a, b) => Number(b.is_favorite) - Number(a.is_favorite) || b.affinity - a.affinity),
      }));
    } catch (err) {
      if (active()) set({ error: err instanceof Error ? err.message : "更新特别关注状态失败" });
    }
  },

  removeQuest: async (questKey: string) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    try {
      const updated = await api.deleteQuest(saveId, questKey);
      if (!active()) return;
      set((state) => ({
        saves: state.saves.map((s) => (s.id === saveId ? updated : s)),
      }));
    } catch (err) {
      if (active()) set({ error: err instanceof Error ? err.message : "删除任务失败" });
    }
  },

  markRumorsRead: async () => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    try {
      const updated = await api.markRumorsRead(saveId);
      if (!active()) return;
      set((state) => ({
        saves: state.saves.map((s) => (s.id === saveId ? updated : s)),
      }));
    } catch {
      // ignore non-critical read marker failure
    }
  },

  updateAvatar: async (saveId, avatar) => {
    const active = session.track();
    const state = get();
    if (state.currentSaveId !== saveId || !state.character) throw new Error("当前角色已切换，请重新打开档案。");
    if (state.isLoading || state.isStreaming || state.isSettling || state.isRollingBack || state.isPulsing || state.isWorldTicking)
      throw new Error("当前存档正在更新，请稍后再保存形象。");
    const saved = await api.updateAvatar(saveId, avatar);
    set(s => active() && s.character
      ? {character: {...s.character, avatar_config: saved}} : s);
  },

  applyGmPatch: async (saveId, patch) => {
    const active = session.track();
    if (get().currentSaveId !== saveId) throw new Error("存档已切换，请重新打开 GM 编辑。");
    const updated = await api.gmPatchState(saveId, patch);
    if (!active()) return;
    set((state) => ({
      character: updated.character,
      npcs: updated.npcs,
      saves: state.saves.map((s) => (s.id === saveId ? updated.save : s)),
        }));
  },
});

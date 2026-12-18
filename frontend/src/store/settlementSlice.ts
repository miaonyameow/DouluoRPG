import type { GameSlice } from "./types.ts";
import { api } from "../api/client.ts";
import type { CritiqueApplyRequest } from "../api/client.ts";

export interface SettlementSlice {
  isSettling: boolean;
  isRollingBack: boolean;
  applyCritique: (payload: CritiqueApplyRequest) => Promise<string[]>;
  confirmState: (messageId: number) => Promise<void>;
  settleMessage: (messageId?: number, notices?: string[]) => Promise<void>;
  rollbackToTurn: (targetTurn: number) => Promise<void>;
}

export const createSettlementSlice: GameSlice<SettlementSlice> = (set, get, session) => ({
  isSettling: false,
  isRollingBack: false,

  applyCritique: async (payload: CritiqueApplyRequest) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return [];
    if (payload.mode === "rewrite_current") {
      void get().runNarration(payload);
      return [];
    }
    const res = await api.critiqueApply(saveId, payload);
    const freshMemories = await api.listMemories(saveId);
    if (!active()) return [];
    set((state) => ({
      character: res.character,
      npcs: res.npcs,
      messages: res.messages.slice(-32),
      hasOlder: res.messages.length > 32,
      memories: freshMemories,
      saves: state.saves.map((s) => (s.id === saveId ? res.save : s)),
      settleWarnings: res.applied_summary,
        }));
    return res.applied_summary;
  },

  confirmState: async (messageId) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId || get().isSettling) return;
    set({ isSettling: true });
    try {
      await api.confirmManualState(saveId, messageId);
      if (active()) await get().selectSave(saveId);
    } catch (err) {
      if (active()) set({ error: err instanceof Error ? err.message : "确认失败" });
    } finally {
      if (active()) set({ isSettling: false });
    }
  },

  settleMessage: async (messageId, notices = []) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId || get().isSettling) return;
    set({ isSettling: true, settleWarnings: [] });
    try {
      const res = await api.settleTurn(saveId, messageId);
      const [freshMemories, freshDirector] = await Promise.all([
        api.listMemories(saveId),
        api.getDirectorState(saveId),
      ]);
      if (!active()) return;
      const warnings = [...notices, ...res.warnings];
      set((state) => ({
        character: res.character,
        npcs: res.npcs,
        saves: state.saves.map((s) => (s.id === saveId ? res.save : s)),
        messages: state.messages.map((m) => {
          if (m.id === res.message_id) {
            return { ...m, state_status: res.state_status, choices: res.choices, journal: res.journal,
              has_snapshot: res.state_status === "done" };
          }
          return m.turn_index <= res.save.current_turn - 15 && (m.has_snapshot || m.can_rewrite)
            ? { ...m, has_snapshot: false, can_rewrite: false } : m;
        }),
        memories: freshMemories,
        directorState: freshDirector,
        settleWarnings: warnings,
        error: res.state_status === "failed" ? `状态结算失败（正文已保留）：${res.error ?? "解析异常"}` : null,
      }));
    } catch (err) {
      if (!active()) return;
      await get().selectSave(saveId);
      if (!active()) return;
      // A post-settlement refresh or optional world update may have failed
      // after the transaction committed. Trust the reloaded message status.
      const message = get().messages.find(m => m.id === messageId);
      if (message?.state_status === "done") {
        set({ settleWarnings: [...notices, "本回合已结算，后续更新未全部完成。请检查往事和活世界。"] });
      } else if (!get().error) {
        set({ error: err instanceof Error ? `状态结算失败：${err.message}` : "状态结算失败" });
      }
    } finally {
      if (active()) set({ isSettling: false });
    }
  },

  rollbackToTurn: async (targetTurn: number) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId || get().isStreaming || get().isSettling || get().isRollingBack) return;
    set({ isRollingBack: true, error: null, settleWarnings: [] });
    try {
      const res = await api.rollbackSave(saveId, targetTurn, "to_turn_end");
      const [freshMemories, freshDirector] = await Promise.all([
        api.listMemories(saveId),
        api.getDirectorState(saveId).catch(() => get().directorState),
      ]);
      if (!active()) return;
      set((state) => ({
        character: res.character,
        npcs: res.npcs,
        messages: res.messages.slice(-32),
        hasOlder: res.messages.length > 32,
        memories: freshMemories,
        directorState: freshDirector,
        saves: state.saves.map((s) => (s.id === saveId ? res.save : s)),
        settleWarnings: [
          `已无损 SL 回溯至第 #${res.restored_turn} 回合（清理后续 ${res.deleted_messages} 条对话与 ${res.deleted_memories} 条记忆）。`,
        ],
      }));
    } catch (err) {
      if (active()) set({ error: err instanceof Error ? `回溯失败：${err.message}` : "回溯失败" });
    } finally {
      if (active()) set({ isRollingBack: false });
    }
  },
});

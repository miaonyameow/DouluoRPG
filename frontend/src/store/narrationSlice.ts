import type { GameSlice } from "./types.ts";
import { api } from "../api/client.ts";
import type { MessageItem, NarrationRequest } from "../api/client.ts";

export interface NarrationSlice {
  messages: MessageItem[];
  draftInput: string;
  isStreaming: boolean;
  danmakuLoadingIds: Record<number, boolean>;
  editMessage: (messageId: number, content: string, cotLog?: string) => Promise<void>;
  abortCurrentStream: () => void;
  generateOpening: (openingPitch?: string, oocDirective?: string) => Promise<void>;
  sendTurn: (content: string, oocDirective?: string) => Promise<void>;
  runNarration: (request: NarrationRequest) => Promise<void>;
  generateDanmakuForMessage: (messageId: number) => Promise<void>;
  regenerateTurn: (targetTurn: number, fate?: boolean) => Promise<void>;
  setDraftInput: (text: string) => void;
}

export const createNarrationSlice: GameSlice<NarrationSlice> = (set, get, session) => ({
  messages: [],
  draftInput: "",
  isStreaming: false,
  danmakuLoadingIds: {},

  editMessage: async (messageId: number, content: string, cotLog?: string) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    const updated = await api.updateMessage(saveId, messageId, {
      content,
      ...(cotLog !== undefined ? { cot_log: cotLog } : {}),
    });
    if (!active()) return;
    set((state) => ({
      messages: state.messages.map((m) => (m.id === messageId ? updated : m)),
        }));
  },

  abortCurrentStream: () => session.controller?.abort(),

  generateOpening: (openingPitch = "", oocDirective = "") =>
    get().runNarration({ opening_pitch: openingPitch, ooc_directive: oocDirective }),

  sendTurn: (content, oocDirective = "") =>
    get().runNarration({ content: content.trim(), ooc_directive: oocDirective }),

  runNarration: async (request) => {
    const { currentSaveId: saveId, isStreaming, isSettling, isRollingBack, isWorldTicking } = get();
    if (!saveId || isStreaming || isSettling || isRollingBack || isWorldTicking || get().isPulsing || get().isLoading) return;
    const action = "content" in request ? request.content : "";
    if ("content" in request && !action) return;
    const controller = new AbortController();
    session.controller = controller;
    const active = () => get().currentSaveId === saveId && session.controller === controller;
    const current = get().saves.find((s) => s.id === saveId);
    const temp: MessageItem = {
      id: -Date.now(), save_id: saveId, turn_index: (current?.current_turn ?? 0) + 1,
      role: "user", content: action, choices: [], state_status: "done", cot_log: "",
      danmaku: null, created_at: new Date().toISOString(),
    };
    const streamTurn = "message_id" in request
      ? get().messages.find(m=>m.id===request.message_id)?.turn_index ?? current?.current_turn ?? 1
      : temp.turn_index;
    session.narration.setState({ streamingText: "", streamStatus: "正在连接模型接口...", streamTurn });
    set((state) => ({
      isStreaming: true,
      settleWarnings: [], error: null,
      messages: action ? [...state.messages, temp] : state.messages,
    }));
    let messageId: number | undefined;
    let failure = "";
    let notices: string[] = [];
    try {
      await api.streamNarration(saveId, request, (ev) => {
        if (!active()) return;
        if (ev.type === "status" && ev.detail) session.narration.setState({ streamStatus: ev.detail });
        if (ev.type === "delta" && ev.content) {
          session.narration.setState((s) => ({ streamingText: s.streamingText + ev.content, streamStatus: "正在挥毫书写..." }));
        }
        if (ev.type === "done") {
          messageId = ev.assistant_message_id;
          notices = ev.notices ?? [];
        }
        if (ev.type === "error") failure = ev.message ?? "生成失败";
      }, controller.signal);
      if (!messageId) throw new Error(failure || "连接提前结束，请检查当前回合。");
    } catch (err) {
      failure = controller.signal.aborted ? "已中止生成。" : err instanceof Error ? err.message : "生成失败";
    }

    try {
      if (!active()) return;
      // On disconnect the final commit may have arrived even if the last SSE event didn't.
      const append = !!messageId && !!action;
      let [page, fullState] = await Promise.all([
        api.getMessagePage(saveId, append ? 2 : 32), api.getSaveState(saveId),
      ]);
      if (!active()) return;
      const latest = fullState.save;
      const advanced = latest.current_turn !== current?.current_turn;
      const incremental = append && latest.current_turn === temp.turn_index &&
        page.messages.length === 2 && page.messages[1].id === messageId &&
        page.messages[0].turn_index === temp.turn_index && page.messages[0].role === "user";
      if (append && !incremental) page = await api.getMessagePage(saveId);
      if (!active()) return;
      set((s) => ({
        messages: incremental ? [...s.messages.filter((m) => m.id !== temp.id), ...page.messages] : page.messages,
        hasOlder: incremental ? s.hasOlder : page.has_more,
        saves: s.saves.map((v) => v.id === saveId ? latest : v),
        character: fullState.character, npcs: fullState.npcs, error: failure || null,
        draftInput: failure && action && !advanced && !s.draftInput ? action : s.draftInput,
            }));
      if (messageId && page.messages.some((m) => m.id === messageId)) {
        void get().settleMessage(messageId, notices);
        if (latest?.enable_danmaku) void get().generateDanmakuForMessage(messageId);
      }
    } catch (err) {
      if (active()) set((s) => ({
        messages: s.messages.filter((m) => m.id !== temp.id),
        error: err instanceof Error ? err.message : "请重新载入存档确认回合状态",
      }));
    } finally {
      if (active()) set({ isStreaming: false });
      if (session.controller === controller) session.controller = null;
    }
  },

  generateDanmakuForMessage: async (messageId: number) => {
    const active = session.track();
    const saveId = get().currentSaveId;
    if (!saveId) return;
    set((state) => ({
      danmakuLoadingIds: { ...state.danmakuLoadingIds, [messageId]: true },
    }));
    try {
      const res = await api.generateDanmaku(saveId, messageId);
      if (!active()) return;
      set((state) => ({
        messages: state.messages.map((m) =>
          m.id === res.message_id ? { ...m, danmaku: res.danmaku } : m,
        ),
      }));
    } catch {
      // Danmaku is strictly non-blocking ambiance; ignore silent failures without disrupting play
    } finally {
      if (active()) set((state) => {
        const next = { ...state.danmakuLoadingIds };
        delete next[messageId];
        return { danmakuLoadingIds: next };
      });
    }
  },

  regenerateTurn: async (targetTurn: number, fate=false) => {
    const target = get().messages.find((m) => m.role === "assistant" && m.turn_index === targetTurn);
    if (!target?.can_rewrite) return;
    await get().runNarration({
      message_id: target.id, fate_reroll:fate, mode: "rewrite_current", rewrite_directive: "",
      memory_patches: [], worldbook_patches: [], character_patch: null, npc_patches: [],
    });
  },

  setDraftInput: (text: string) => set({ draftInput: text }),
});

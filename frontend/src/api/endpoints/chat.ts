import { requestJson } from "../http.ts";
import type {
  CritiqueAnalyzeResponse, CritiqueApplyRequest, CritiqueApplyResponse, CritiqueMode, MessageItem,
  PromptPreviewResponse, RollbackResponse, SaveFullState, TurnDanmakuResponse, TurnSettleResponse,
} from "../types/index.ts";

export const chatApi = {
  getMessagePage: (saveId: number, limit = 32, beforeId?: number) => {
    const sp = new URLSearchParams({ limit: String(limit) });
    if (beforeId) sp.set("before_id", String(beforeId));
    return requestJson<{ messages: MessageItem[]; has_more: boolean }>(
      `/api/saves/${saveId}/messages/page?${sp}`,
    );
  },

  getMessage: (saveId: number, id: number) =>
    requestJson<MessageItem>(`/api/saves/${saveId}/messages/${id}`),

  getSaveMessages: (saveId: number) =>
    requestJson<MessageItem[]>(`/api/saves/${saveId}/messages`),

  updateMessage: (
    saveId: number,
    messageId: number,
    payload: { content: string; cot_log?: string },
  ) =>
    requestJson<MessageItem>(`/api/saves/${saveId}/messages/${messageId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  confirmManualState: (saveId: number, messageId: number) =>
    requestJson<SaveFullState>(`/api/saves/${saveId}/turn/confirm/${messageId}`, { method: "POST" }),

  settleTurn: (saveId: number, messageId?: number) =>
    requestJson<TurnSettleResponse>(`/api/saves/${saveId}/turn/settle`, {
      method: "POST",
      body: JSON.stringify({ message_id: messageId ?? null }),
    }),

  rollbackSave: (
    saveId: number,
    target_turn: number,
    mode: "to_turn_end" | "before_turn" = "to_turn_end",
  ) =>
    requestJson<RollbackResponse>(`/api/saves/${saveId}/rollback?message_limit=33`, {
      method: "POST",
      body: JSON.stringify({ target_turn, mode }),
    }),

  generateDanmaku: (saveId: number, messageId?: number) =>
    requestJson<TurnDanmakuResponse>(`/api/saves/${saveId}/turn/danmaku`, {
      method: "POST",
      body: JSON.stringify({ message_id: messageId ?? null }),
    }),

  critiqueAnalyze: (saveId: number, payload: { message_id?: number | null; feedback: string; mode: CritiqueMode }) =>
    requestJson<CritiqueAnalyzeResponse>(`/api/saves/${saveId}/critique/analyze`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  critiqueApply: (saveId: number, payload: CritiqueApplyRequest) =>
    requestJson<CritiqueApplyResponse>(`/api/saves/${saveId}/critique/apply?message_limit=33`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getPromptPreview: (saveId: number, userInput = "", worldbookBudget?: number) => {
    const sp = new URLSearchParams({
      user_input: userInput,
    });
    if (worldbookBudget !== undefined) sp.set("worldbook_budget", String(worldbookBudget));
    return requestJson<PromptPreviewResponse>(
      `/api/saves/${saveId}/prompt-preview?${sp.toString()}`,
    );
  },
};

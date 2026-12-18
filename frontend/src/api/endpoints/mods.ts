import { requestJson } from "../http.ts";
import type {
  ModActionResponse, ModManifest, SaveFullState,
} from "../types/index.ts";

export const modsApi = {
  listMods: () => requestJson<ModManifest[]>("/api/mods"),

  enableMod: (
    saveId: number,
    modId: string,
    options?: {
      initial_state?: Record<string, unknown>;
      apply_recommended_settings?: boolean;
    },
  ) =>
    requestJson<ModActionResponse>(`/api/saves/${saveId}/mods/enable`, {
      method: "POST",
      body: JSON.stringify({
        mod_id: modId,
        initial_state: options?.initial_state ?? null,
        apply_recommended_settings: options?.apply_recommended_settings ?? false,
      }),
    }),

  disableMod: (saveId: number, modId: string) =>
    requestJson<ModActionResponse>(`/api/saves/${saveId}/mods/disable`, {
      method: "POST",
      body: JSON.stringify({ mod_id: modId }),
    }),

  updateModState: (saveId: number, modId: string, state: Record<string, unknown>) =>
    requestJson<SaveFullState>(`/api/saves/${saveId}/mods/${encodeURIComponent(modId)}/state`, {
      method: "PATCH",
      body: JSON.stringify({ state }),
    }),

  runModAction: (
    saveId: number,
    modId: string,
    action: string,
    payload: Record<string, unknown> = {},
  ) =>
    requestJson<ModActionResponse>(`/api/saves/${saveId}/mods/${encodeURIComponent(modId)}/action`, {
      method: "POST",
      body: JSON.stringify({ action, payload }),
    }),
};

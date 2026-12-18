import { requestJson } from "../http.ts";
import type {
  ParseSTPresetResponse, PresetItem, PresetPromptItem, PresetSamplingParams,
} from "../types/index.ts";

export const presetsApi = {
  parseStPreset: (raw_json: Record<string, unknown>, name = "") =>
    requestJson<ParseSTPresetResponse>("/api/presets/parse-st", {
      method: "POST",
      body: JSON.stringify({ name, raw_json }),
    }),

  listPresets: () => requestJson<PresetItem[]>("/api/presets"),

  createPreset: (payload: {
    name: string;
    sampling_params: PresetSamplingParams;
    prompts: PresetPromptItem[];
    is_active: boolean;
  }) =>
    requestJson<PresetItem>("/api/presets", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updatePreset: (
    presetId: number,
    payload: {
      name?: string;
      sampling_params?: PresetSamplingParams;
      prompts?: PresetPromptItem[];
      is_active?: boolean;
    },
  ) =>
    requestJson<PresetItem>(`/api/presets/${presetId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  activatePreset: (presetId: number, saveId?: number | null) => {
    const qs = saveId ? `?save_id=${saveId}` : "";
    return requestJson<PresetItem>(`/api/presets/${presetId}/activate${qs}`, {
      method: "POST",
    });
  },

  deactivateAllPresets: (saveId?: number | null) => {
    const qs = saveId ? `?save_id=${saveId}` : "";
    return requestJson<{ deactivated: boolean }>(`/api/presets/deactivate-all${qs}`, {
      method: "POST",
    });
  },

  deletePreset: (presetId: number) =>
    requestJson<void>(`/api/presets/${presetId}`, { method: "DELETE" }),
};

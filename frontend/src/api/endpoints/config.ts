import type { GenerationTestResult, ModelCall, ModelTestResult } from "../types/common.ts";
import { requestJson } from "../http.ts";
import type { AgentRole, ApiProfileItem, FetchModelsResponse } from "../types/index.ts";

export const configApi = {
  testRole: (role: AgentRole) => requestJson<ModelTestResult>("/api/config/test-role/"+role,{method:"POST"}),
  testGeneration: () => requestJson<GenerationTestResult>("/api/config/test-generation", { method: "POST" }),
  getModelUsage: () => requestJson<{clients: number; calls: ModelCall[]}>("/api/config/model-usage"),
  health: () => requestJson<{ status: string; version?: string }>("/api/health"),

  getApiProfiles: async (): Promise<ApiProfileItem[]> => {
    const data = await requestJson<{ profiles: ApiProfileItem[] }>("/api/config/api-profiles");
    return data.profiles;
  },

  updateApiProfiles: async (profiles: ApiProfileItem[]): Promise<ApiProfileItem[]> => {
    const data = await requestJson<{ profiles: ApiProfileItem[] }>("/api/config/api-profiles", {
      method: "PUT",
      body: JSON.stringify({ profiles }),
    });
    return data.profiles;
  },

  fetchAvailableModels: (payload: { connection?:ApiProfileItem["connection"]; base_url: string; api_key: string; role?: AgentRole; use_saved_key?: boolean }) =>
    requestJson<FetchModelsResponse>("/api/config/models", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};

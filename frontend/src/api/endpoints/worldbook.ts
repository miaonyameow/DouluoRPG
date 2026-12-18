import { requestJson } from "../http.ts";
import type { CanonLoreSearchResponse, WorldbookEntryItem, WorldbookEntryPayload } from "../types/index.ts";

export const worldbookApi = {
  listWorldbook: (params?: {
    save_id?: number | null;
    scope?: "global" | "save_only" | "merged";
    layer?: string;
    era_scope?: string;
    q?: string;
  }) => {
    const sp = new URLSearchParams();
    if (params?.save_id != null) sp.set("save_id", String(params.save_id));
    if (params?.scope) sp.set("scope", params.scope);
    if (params?.layer) sp.set("layer", params.layer);
    if (params?.era_scope) sp.set("era_scope", params.era_scope);
    if (params?.q) sp.set("q", params.q);
    const qs = sp.toString();
    return requestJson<WorldbookEntryItem[]>(`/api/worldbook${qs ? `?${qs}` : ""}`);
  },

  createWorldbookEntry: (payload: WorldbookEntryPayload) =>
    requestJson<WorldbookEntryItem>("/api/worldbook", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateWorldbookEntry: (entryId: number, payload: Partial<WorldbookEntryPayload>) =>
    requestJson<WorldbookEntryItem>(`/api/worldbook/${entryId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteWorldbookEntry: (entryId: number) =>
    requestJson<void>(`/api/worldbook/${entryId}`, { method: "DELETE" }),

  importWorldbook: (payload: {
    save_id?: number | null;
    replace_existing?: boolean;
    entries: WorldbookEntryPayload[];
  }) =>
    requestJson<{ imported: number; updated: number; total: number }>("/api/worldbook/import", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  exportWorldbook: (saveId?: number | null, scope: "global" | "save_only" | "merged" = "global") => {
    const sp = new URLSearchParams({ scope });
    if (saveId != null) sp.set("save_id", String(saveId));
    return requestJson<{ count: number; entries: WorldbookEntryPayload[] }>(
      `/api/worldbook/export?${sp.toString()}`,
    );
  },

  reseedWorldbook: () =>
    requestJson<{ seeded: number }>("/api/worldbook/reseed", { method: "POST" }),

  searchCanonLore: (params: {
    q: string;
    era?: string;
    max_progress?: number;
    include_secrets?: boolean;
    limit?: number;
  }) => {
    const sp = new URLSearchParams({ q: params.q });
    if (params.era) sp.set("era", params.era);
    if (params.max_progress != null) sp.set("max_progress", String(params.max_progress));
    if (params.include_secrets) sp.set("include_secrets", "true");
    if (params.limit != null) sp.set("limit", String(params.limit));
    return requestJson<CanonLoreSearchResponse>(`/api/worldbook/lore-search?${sp.toString()}`);
  },
};

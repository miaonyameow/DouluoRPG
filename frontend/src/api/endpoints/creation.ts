import { requestJson } from "../http.ts";
import type {
  CharacterCreatePayload, CharacterCreatorPresetItem, DeducePregameButterfliesResponse, EraType,
  ExpandCharacterResponse, MartialSoulCatalogItem, ParseLoreResponse,
  RegenerateOpeningPitchResponse, SpecialTalentCatalogItem, TimelineCatalogItem,
  WritingStylePresetItem,
} from "../types/index.ts";

export const creationApi = {
  getMartialSoulsCatalog: (params?: { era?: string; quality?: string; category?: string; q?: string }) => {
    const qs = new URLSearchParams();
    if (params?.era) qs.set("era", params.era);
    if (params?.quality) qs.set("quality", params.quality);
    if (params?.category) qs.set("category", params.category);
    if (params?.q) qs.set("q", params.q);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return requestJson<{ items: MartialSoulCatalogItem[]; total: number }>(
      `/api/catalog/martial-souls${suffix}`,
    );
  },

  getSpecialTalentsCatalog: (params?: { category?: string; q?: string }) => {
    const qs = new URLSearchParams();
    if (params?.category) qs.set("category", params.category);
    if (params?.q) qs.set("q", params.q);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return requestJson<{ items: SpecialTalentCatalogItem[]; total: number }>(
      `/api/catalog/special-talents${suffix}`,
    );
  },

  getTimelineCatalog: (era: EraType, tier: "major" | "minor" | "all" = "major") =>
    requestJson<{
      era: EraType;
      default_year: number;
      min_year: number;
      max_year: number;
      items: TimelineCatalogItem[];
      total: number;
    }>(`/api/catalog/timeline?era=${era}&tier=${tier}`),

  getWritingStylesCatalog: () =>
    requestJson<{ items: WritingStylePresetItem[] }>("/api/catalog/writing-styles"),

  expandCharacter: (payload: {
    era: EraType;
    start_year?: number | null;
    start_date?: string;
    start_location?: string;
    pregame_backstory?: string;
    pregame_butterflies?: string[];
    is_awakening_start?: boolean;
    enabled_mods?: string[];
    character: CharacterCreatePayload;
  }) =>
    requestJson<ExpandCharacterResponse>("/api/saves/expand-character", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  regenerateOpeningPitch: (payload: {
    era: EraType;
    start_year?: number | null;
    start_date?: string;
    start_location?: string;
    pregame_backstory?: string;
    pregame_butterflies?: string[];
    character: CharacterCreatePayload;
    previous_pitch?: string;
  }) =>
    requestJson<RegenerateOpeningPitchResponse>("/api/saves/regenerate-opening-pitch", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deducePregameButterflies: (payload: {
    era: EraType;
    start_year?: number | null;
    start_date?: string;
    start_location?: string;
    pregame_backstory: string;
    character: CharacterCreatePayload;
    enabled_mods: string[];
  }) =>
    requestJson<DeducePregameButterfliesResponse>("/api/saves/deduce-pregame-butterflies", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listCharacterPresets: () =>
    requestJson<CharacterCreatorPresetItem[]>("/api/saves/character-presets"),

  saveCharacterPreset: (payload: {
    name: string;
    era: EraType;
    summary: string;
    payload: Record<string, unknown>;
  }) =>
    requestJson<CharacterCreatorPresetItem>("/api/saves/character-presets", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteCharacterPreset: (presetId: number) =>
    requestJson<void>(`/api/saves/character-presets/${presetId}`, {
      method: "DELETE",
    }),

  parseLore: (long_lore: string, era: EraType) =>
    requestJson<ParseLoreResponse>("/api/saves/parse-lore", {
      method: "POST",
      body: JSON.stringify({ long_lore, era }),
    }),
};

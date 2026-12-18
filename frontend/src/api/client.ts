import { destinyApi } from "./endpoints/destiny.ts";
import { readingApi } from "./endpoints/reading.ts";
import { configApi } from "./endpoints/config.ts";
import { creationApi } from "./endpoints/creation.ts";
import { savesApi } from "./endpoints/saves.ts";
import { modsApi } from "./endpoints/mods.ts";
import { chatApi } from "./endpoints/chat.ts";
import { memoryApi } from "./endpoints/memory.ts";
import { worldApi } from "./endpoints/world.ts";
import { presetsApi } from "./endpoints/presets.ts";
import { worldbookApi } from "./endpoints/worldbook.ts";
import { streamNarration } from "./stream.ts";

export type * from "./types/index.ts";

export const api = {
  ...destinyApi,
  ...readingApi,
  ...configApi,
  ...creationApi,
  ...savesApi,
  ...modsApi,
  ...chatApi,
  ...memoryApi,
  ...worldApi,
  ...presetsApi,
  ...worldbookApi,
  streamNarration,
};

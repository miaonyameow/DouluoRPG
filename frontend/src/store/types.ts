import type { StoreApi } from "zustand";
import type { SaveSession } from "./session.ts";
import type { SavesSlice } from "./savesSlice.ts";
import type { NarrationSlice } from "./narrationSlice.ts";
import type { SettlementSlice } from "./settlementSlice.ts";
import type { SettingsSlice } from "./settingsSlice.ts";
import type { CharacterSlice } from "./characterSlice.ts";
import type { ModsSlice } from "./modsSlice.ts";
import type { MemorySlice } from "./memorySlice.ts";
import type { DirectorSlice } from "./directorSlice.ts";
import type { UiSlice } from "./uiSlice.ts";

export type GameState =
  SavesSlice &
  NarrationSlice &
  SettlementSlice &
  SettingsSlice &
  CharacterSlice &
  ModsSlice &
  MemorySlice &
  DirectorSlice &
  UiSlice;

export type GameSlice<T> = (
  set: StoreApi<GameState>["setState"],
  get: StoreApi<GameState>["getState"],
  session: SaveSession,
) => T;

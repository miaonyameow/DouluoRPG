import { useShallow } from "zustand/react/shallow";
import { create } from "zustand";
import type { GameState } from "./types.ts";
import { createSaveSession } from "./session.ts";
import { createSavesSlice } from "./savesSlice.ts";
import { createNarrationSlice } from "./narrationSlice.ts";
import { createSettlementSlice } from "./settlementSlice.ts";
import { createSettingsSlice } from "./settingsSlice.ts";
import { createCharacterSlice } from "./characterSlice.ts";
import { createModsSlice } from "./modsSlice.ts";
import { createMemorySlice } from "./memorySlice.ts";
import { createDirectorSlice } from "./directorSlice.ts";
import { createUiSlice } from "./uiSlice.ts";

export function createGameStores() {
  const session = createSaveSession();
  const useGameStore = create<GameState>((set, get) => ({
    ...createSavesSlice(set, get, session),
    ...createNarrationSlice(set, get, session),
    ...createSettlementSlice(set, get, session),
    ...createSettingsSlice(set, get, session),
    ...createCharacterSlice(set, get, session),
    ...createModsSlice(set, get, session),
    ...createMemorySlice(set, get, session),
    ...createDirectorSlice(set, get, session),
    ...createUiSlice(set, get, session),
  }));
  return { useGameStore, useNarrationStore: session.narration };
}

export const { useGameStore, useNarrationStore } = createGameStores();

/** Subscribe only to the requested fields, keeping action references stable. */
export function useGameFields<K extends keyof GameState>(...keys: K[]): Pick<GameState, K> {
  return useGameStore(useShallow((state) =>
    Object.fromEntries(keys.map((key) => [key, state[key]])) as Pick<GameState, K>,
  ));
}

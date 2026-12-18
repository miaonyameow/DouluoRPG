import { computeTieredMaxMp } from "../../../rules/soulPower.ts";
import { ERA_META } from "./rules.ts";
import type { CharacterCreatePayload, NarrativePov, SaveCreatePayload } from "../../../api/client.ts";
import type { CharacterDraft } from "./useCharacterDraft.ts";

export type Adventure = SaveCreatePayload & {
  start_year: number | null;
  current_date: string;
  season: string;
  current_location: string;
  narrative_pov: NarrativePov;
  writing_style: string;
  opening_pitch: string;
  is_awakening_start: boolean;
  auto_generate_opening: boolean;
  enabled_mods: string[];
  character: CharacterCreatePayload;
};

export interface CharacterCreatorWizardProps {
  onSubmitCreate: (payload: Adventure) => Promise<void>;
}

export function buildDraftCharacter(draft: CharacterDraft): CharacterCreatePayload {
  const {
    saveName, avatarConfig, charName, title, gender, orientation, goldCoins, personality,
    appearance, background, combatStyle, inventory, specialTalents, enableDouluo, innateSoulPower,
    soulPower, martialSouls, selectedMods, modStates, summaryCard, parsedAge, computedBirthYear,
  } = draft;
  const maxMp = computeTieredMaxMp(soulPower);
  const pickedModStates: Record<string, Record<string, unknown>> = {};
  for (const mid of selectedMods) {
    if (modStates[mid]) {
      pickedModStates[mid] = structuredClone(modStates[mid]);
    } else {
      pickedModStates[mid] = {};
    }
  }

  return {
    name: charName.trim() || saveName.trim() || "无名旅者",
    title: title.trim(),
    long_lore: summaryCard.trim(),
    profile: {
      age: parsedAge,
      birth_year: computedBirthYear,
      gender: gender.trim(),
      sexual_orientation: orientation.trim(),
      personality: personality.trim(),
      appearance: appearance.trim(),
      background: background.trim(),
      combat_style: combatStyle.trim(),
      summary_card: summaryCard.trim(),
    },
    avatar_config: avatarConfig,
    soul_bones: [],
    special_talents: specialTalents,
    status_tags: ["初入斗罗"],
    enable_douluo: enableDouluo,
    douluo_state: {
      soul_power: Math.max(0, Math.min(100, soulPower)),
      is_bottleneck: false,
      rank_title: "魂士",
      innate_soul_power: Math.max(0, Math.min(20, innateSoulPower)),
      current_mp: maxMp,
      max_mp: maxMp,
      cultivation_progress: 0,
      overflow_progress: 0,
      martial_souls: martialSouls.filter((m) => m.name.trim()),
    },
    mod_states: pickedModStates,
    gold_coins: Math.max(0, goldCoins),
    categorized_inventory: inventory,
  };
}

export function buildAdventure(draft: CharacterDraft): Adventure {
  const {
    saveName, era, narrativePov, writingStyle, startYear, currentDate, season, location, charName,
    isAwakeningStart, selectedMods, pregameBackstory, pregameEventUpdates, pregameButterflies,
    pregameNpcOverrides, openingPitch, autoGenerateOpening,
  } = draft;
  const effectiveSaveName = saveName.trim() || `${charName.trim() || "无名旅者"}的斗罗之旅`;
  const character = buildDraftCharacter(draft);
  return {
    name: effectiveSaveName,
    era,
    start_year: startYear || null,
    current_date: currentDate.trim() || `斗罗历${startYear}年`,
    season,
    current_location: location.trim() || ERA_META[era].defaultLoc,
    narrative_pov: narrativePov,
    writing_style: writingStyle,
    pregame_backstory: pregameBackstory.trim(),
    pregame_event_updates: pregameEventUpdates,
    pregame_butterflies: pregameButterflies,
    pregame_npc_overrides: pregameNpcOverrides,
    opening_pitch: openingPitch.trim(),
    is_awakening_start: isAwakeningStart,
    auto_generate_opening: autoGenerateOpening,
    enabled_mods: selectedMods,
    character,
  };
}

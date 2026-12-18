import { draftValue, readDraft, storeDraft } from "./localDraft.ts";
import { useEffect, useMemo, useState } from "react";
import { api } from "../../../api/client.ts";
import { useGameStore } from "../../../store/gameStore.ts";
import { NEW_AVATAR } from "../../pixel/wardrobe/model.ts";
import { ERA_META, expectedInitialRingCount } from "./rules.ts";
import type {
  AvatarConfig, CategorizedInventory, EraType, MartialSoul, MartialSoulCatalogItem, ModManifest,
  NarrativePov, PregameButterflyDraft, PregameEventUpdate, PregameNpcOverride,
  SpecialTalentCatalogItem, SpecialTalentCategory, SpecialTalentItem, TimelineCatalogItem,
  WritingStylePresetItem,
} from "../../../api/client.ts";

export type InvDraftKind = "equipment" | "soul_tools" | "consumables" | "tokens";

// State lives above the four conditional steps so navigation never discards edits.
export function useCharacterDraft() {
  const availableMods = useGameStore(state => state.availableMods);
  const [saved] = useState(readDraft);
  const [storageFailed, setStorageFailed] = useState(false);
  const [step, setStep] = useState<1 | 2 | 3 | 4>(() => draftValue(saved, "step", 1));

  // Step 1: Era, Timeline, POV & Writing Style
  const [saveName, setSaveName] = useState(() => draftValue(saved, "saveName", ""));
  const [era, setEra] = useState<EraType>(() => draftValue(saved, "era", "douluo_1"));
  const [narrativePov, setNarrativePov] = useState<NarrativePov>(() => draftValue(saved, "narrativePov", "second"));
  const [writingStyle, setWritingStyle] = useState<string>(() => draftValue(saved, "writingStyle", "douluo_canon"));
  const [styleOptions, setStyleOptions] = useState<WritingStylePresetItem[]>([]);
  const [startYear, setStartYear] = useState<number>(() => draftValue(saved, "startYear", 2637));
  const [currentDate, setCurrentDate] = useState(() => draftValue(saved, "currentDate", "斗罗历2637年6月"));
  const [season, setSeason] = useState(() => draftValue(saved, "season", "夏季"));
  const [location, setLocation] = useState(() => draftValue(saved, "location", "圣魂村"));
  const [selectedEventKey, setSelectedEventKey] = useState<string>(() => draftValue(saved, "selectedEventKey", "d1_01_awakening_noding"));
  const [timelineTier, setTimelineTier] = useState<"major" | "all">(() => draftValue(saved, "timelineTier", "major"));
  const [timelineItems, setTimelineItems] = useState<TimelineCatalogItem[]>([]);

  // Step 2: Character Profile, 2D Pixel Avatar, Initial Items & Talents
  const [avatarConfig, setAvatarConfig] = useState<AvatarConfig>(() => draftValue(saved, "avatarConfig", NEW_AVATAR));
  const [charName, setCharName] = useState(() => draftValue(saved, "charName", ""));
  const [title, setTitle] = useState(() => draftValue(saved, "title", ""));
  const [age, setAge] = useState<string>(() => draftValue(saved, "age", "12"));
  const [gender, setGender] = useState(() => draftValue(saved, "gender", "男"));
  const [orientation, setOrientation] = useState(() => draftValue(saved, "orientation", "异性恋"));
  const [goldCoins, setGoldCoins] = useState<number>(() => draftValue(saved, "goldCoins", 20));
  const [personality, setPersonality] = useState(() => draftValue(saved, "personality", ""));
  const [appearance, setAppearance] = useState(() => draftValue(saved, "appearance", ""));
  const [background, setBackground] = useState(() => draftValue(saved, "background", ""));
  const [combatStyle, setCombatStyle] = useState(() => draftValue(saved, "combatStyle", ""));

  // Inventory builder
  const [inventory, setInventory] = useState<CategorizedInventory>(() => draftValue(saved, "inventory", {
    soul_tools: [],
    equipment: [],
    consumables: [],
    tokens: [],
  }));
  const [itemKind, setItemKind] = useState<InvDraftKind>(() => draftValue(saved, "itemKind", "equipment"));
  const [itemName, setItemName] = useState(() => draftValue(saved, "itemName", ""));
  const [itemSub, setItemSub] = useState(() => draftValue(saved, "itemSub", ""));
  const [itemQty, setItemQty] = useState(() => draftValue(saved, "itemQty", 1));
  const [itemDesc, setItemDesc] = useState(() => draftValue(saved, "itemDesc", ""));

  // Special Talents builder
  const [specialTalents, setSpecialTalents] = useState<SpecialTalentItem[]>(() => draftValue(saved, "specialTalents", []));
  const [talentCatalog, setTalentCatalog] = useState<SpecialTalentCatalogItem[]>([]);
  const [customTalName, setCustomTalName] = useState(() => draftValue(saved, "customTalName", ""));
  const [customTalCat, setCustomTalCat] = useState<SpecialTalentCategory>(() => draftValue(saved, "customTalCat", "体质/机缘"));
  const [customTalSource, setCustomTalSource] = useState(() => draftValue(saved, "customTalSource", ""));
  const [customTalDesc, setCustomTalDesc] = useState(() => draftValue(saved, "customTalDesc", ""));

  // Step 3: Martial Souls & Power Track
  const [enableDouluo, setEnableDouluo] = useState(() => draftValue(saved, "enableDouluo", true));
  const [innateSoulPower, setInnateSoulPower] = useState(() => draftValue(saved, "innateSoulPower", 8));
  const [soulPower, setSoulPower] = useState(() => draftValue(saved, "soulPower", 10));
  const [isAwakeningStart, setIsAwakeningStart] = useState(() => draftValue(saved, "isAwakeningStart", true));
  const [martialSouls, setMartialSouls] = useState<MartialSoul[]>(() => draftValue(saved, "martialSouls", [
    {
      name: "七杀剑",
      type: "强攻系器武魂",
      quality_grade: "A",
      quality_label: "顶级武魂",
      attributes: ["金", "极致杀伐剑意"],
      traits: "大陆攻击力最顶尖的剑类器武魂之一，一剑出而万剑臣服，凌厉无匹。",
      description: "重攻击轻防御，剑势愈战愈烈。",
      ringless: false,
      rings: [],
      innate_skills: [],
    },
  ]));
  const [activeSoulIdx, setActiveSoulIdx] = useState(() => draftValue(saved, "activeSoulIdx", 0));
  const [msCatalog, setMsCatalog] = useState<MartialSoulCatalogItem[]>([]);
  const [msSearch, setMsSearch] = useState(() => draftValue(saved, "msSearch", ""));
  const [msQualityFilter, setMsQualityFilter] = useState<string>(() => draftValue(saved, "msQualityFilter", "all"));
  const [msEraOnly, setMsEraOnly] = useState<boolean>(() => draftValue(saved, "msEraOnly", false));

  // Pluggable MOD Selection & Per-MOD Initial State
  const [selectedMods, setSelectedMods] = useState<string[]>(() => draftValue(saved, "selectedMods", []));
  const [modStates, setModStates] = useState<Record<string, Record<string, unknown>>>(() => draftValue(saved, "modStates", {}));
  const [modNotice, setModNotice] = useState<string | null>(null);
  const [pendingSoftMod, setPendingSoftMod] = useState<{
    mod: ModManifest;
    conflicts: Array<{ name: string; note: string }>;
  } | null>(null);

  // V0.0.4 Pregame Backstory & Deduced Butterfly Review (Item 13)
  const [pregameBackstory, setPregameBackstory] = useState(() => draftValue(saved, "pregameBackstory", ""));
  const [deducingButterflies, setDeducingButterflies] = useState(false);
  const [pregameSummary, setPregameSummary] = useState(() => draftValue(saved, "pregameSummary", ""));
  const [pregameEventUpdates, setPregameEventUpdates] = useState<PregameEventUpdate[]>(() => draftValue(saved, "pregameEventUpdates", []));
  const [pregameButterflies, setPregameButterflies] = useState<PregameButterflyDraft[]>(() => draftValue(saved, "pregameButterflies", []));
  const [pregameNpcOverrides, setPregameNpcOverrides] = useState<PregameNpcOverride[]>(() => draftValue(saved, "pregameNpcOverrides", []));

  // Step 4: AI Expansion, Summary Card & Brief Opening Pitch
  const [summaryCard, setSummaryCard] = useState(() => draftValue(saved, "summaryCard", ""));
  const [openingPitch, setOpeningPitch] = useState(() => draftValue(saved, "openingPitch", ""));
  const [autoGenerateOpening, setAutoGenerateOpening] = useState(() => draftValue(saved, "autoGenerateOpening", true));
  const [regenPitching, setRegenPitching] = useState(false);
  const [expanding, setExpanding] = useState(false);
  const [expandNote, setExpandNote] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    if (!creating) setStorageFailed(!storeDraft({
      step, saveName, era, narrativePov, writingStyle, startYear, currentDate, season, location,
      selectedEventKey, timelineTier, avatarConfig, charName, title, age, gender, orientation,
      goldCoins, personality, appearance, background, combatStyle, inventory, itemKind, itemName,
      itemSub, itemQty, itemDesc, specialTalents, customTalName, customTalCat, customTalSource,
      customTalDesc, enableDouluo, innateSoulPower, soulPower, isAwakeningStart, martialSouls,
      activeSoulIdx, msSearch, msQualityFilter, msEraOnly, selectedMods, modStates,
      pregameBackstory, pregameSummary, pregameEventUpdates, pregameButterflies,
      pregameNpcOverrides, summaryCard, openingPitch, autoGenerateOpening,
    }));
  }, [
    step, saveName, era, narrativePov, writingStyle, startYear, currentDate, season, location,
    selectedEventKey, timelineTier, avatarConfig, charName, title, age, gender, orientation,
    goldCoins, personality, appearance, background, combatStyle, inventory, itemKind, itemName,
    itemSub, itemQty, itemDesc, specialTalents, customTalName, customTalCat, customTalSource,
    customTalDesc, enableDouluo, innateSoulPower, soulPower, isAwakeningStart, martialSouls,
    activeSoulIdx, msSearch, msQualityFilter, msEraOnly, selectedMods, modStates,
    pregameBackstory, pregameSummary, pregameEventUpdates, pregameButterflies,
    pregameNpcOverrides, summaryCard, openingPitch, autoGenerateOpening, creating,
  ]);

  // Load catalogs
  useEffect(() => {
    let current = true;
    api.getTimelineCatalog(era, timelineTier)
      .then(res => { if (current) setTimelineItems(res.items); })
      .catch(() => { if (current) setTimelineItems([]); });
    return () => { current = false; };
  }, [era, timelineTier]);

  useEffect(() => {
    api
      .getMartialSoulsCatalog()
      .then((res) => setMsCatalog(res.items))
      .catch(() => setMsCatalog([]));
    api
      .getSpecialTalentsCatalog()
      .then((res) => setTalentCatalog(res.items))
      .catch(() => setTalentCatalog([]));
    api
      .getWritingStylesCatalog()
      .then((res) => setStyleOptions(res.items))
      .catch(() => setStyleOptions([]));
  }, []);

  const parsedAge = age.trim() === "" ? null : Math.max(1, Math.min(200, Number(age) || 0));
  const computedBirthYear = parsedAge !== null && startYear ? startYear - parsedAge : null;

  const selectedManifests = useMemo(
    () => selectedMods.map((id) => availableMods.find((m) => m.id === id)).filter((m): m is ModManifest => Boolean(m)),
    [selectedMods, availableMods],
  );
  const hideMartialSoulPicker = selectedManifests.some((m) => m.douluo_binding?.hide_martial_soul_picker);
  const allowNoMartialSoul = selectedManifests.some((m) => m.douluo_binding?.allow_no_martial_soul);
  const isNonOpeningStart = startYear > ERA_META[era].defaultYear;
  const expectedRings =
    enableDouluo && !hideMartialSoulPicker
      ? expectedInitialRingCount(soulPower, isAwakeningStart)
      : 0;
  const totalConfiguredRings = martialSouls.reduce((acc, ms) => acc + (ms.ringless ? 0 : (ms.rings?.length ?? 0)), 0);

  const activeSoul = martialSouls[activeSoulIdx] ?? null;

  return {
    storageFailed,
    availableMods, step, setStep, saveName, setSaveName, era, setEra, narrativePov,
    setNarrativePov, writingStyle, setWritingStyle, styleOptions, setStyleOptions, startYear,
    setStartYear, currentDate, setCurrentDate, season, setSeason, location, setLocation,
    selectedEventKey, setSelectedEventKey, timelineTier, setTimelineTier, timelineItems,
    setTimelineItems, avatarConfig, setAvatarConfig, charName, setCharName, title, setTitle, age,
    setAge, gender, setGender, orientation, setOrientation, goldCoins, setGoldCoins, personality,
    setPersonality, appearance, setAppearance, background, setBackground, combatStyle,
    setCombatStyle, inventory, setInventory, itemKind, setItemKind, itemName, setItemName,
    itemSub, setItemSub, itemQty, setItemQty, itemDesc, setItemDesc, specialTalents,
    setSpecialTalents, talentCatalog, setTalentCatalog, customTalName, setCustomTalName,
    customTalCat, setCustomTalCat, customTalSource, setCustomTalSource, customTalDesc,
    setCustomTalDesc, enableDouluo, setEnableDouluo, innateSoulPower, setInnateSoulPower,
    soulPower, setSoulPower, isAwakeningStart, setIsAwakeningStart, martialSouls, setMartialSouls,
    activeSoulIdx, setActiveSoulIdx, msCatalog, setMsCatalog, msSearch, setMsSearch,
    msQualityFilter, setMsQualityFilter, msEraOnly, setMsEraOnly, selectedMods, setSelectedMods,
    modStates, setModStates, modNotice, setModNotice, pendingSoftMod, setPendingSoftMod,
    pregameBackstory, setPregameBackstory, deducingButterflies, setDeducingButterflies,
    pregameSummary, setPregameSummary, pregameEventUpdates, setPregameEventUpdates,
    pregameButterflies, setPregameButterflies, pregameNpcOverrides, setPregameNpcOverrides,
    summaryCard, setSummaryCard, openingPitch, setOpeningPitch, autoGenerateOpening,
    setAutoGenerateOpening, regenPitching, setRegenPitching, expanding, setExpanding, expandNote,
    setExpandNote, creating, setCreating, parsedAge, computedBirthYear, hideMartialSoulPicker,
    allowNoMartialSoul, isNonOpeningStart, expectedRings, totalConfiguredRings, activeSoul,
  };
}

export type CharacterDraft = ReturnType<typeof useCharacterDraft>;

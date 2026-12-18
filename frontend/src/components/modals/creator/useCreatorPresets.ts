import { useEffect, useState } from "react";
import { api } from "../../../api/client.ts";
import { DEFAULT_AVATAR_CONFIG } from "../../pixel/PixelAvatarStage";
import type {
  AvatarConfig, CategorizedInventory, CharacterCreatorPresetItem, MartialSoul,
  PregameButterflyDraft, PregameEventUpdate, PregameNpcOverride, SpecialTalentItem,
} from "../../../api/client.ts";
import type { CharacterDraft } from "./useCharacterDraft.ts";

export function useCreatorPresets(draft: CharacterDraft) {
  const {
    availableMods, saveName, setSaveName, era, setEra, narrativePov, setNarrativePov,
    writingStyle, setWritingStyle, startYear, setStartYear, currentDate, setCurrentDate, season,
    setSeason, location, setLocation, selectedEventKey, setSelectedEventKey, avatarConfig,
    setAvatarConfig, charName, setCharName, title, setTitle, age, setAge, gender, setGender,
    orientation, setOrientation, goldCoins, setGoldCoins, personality, setPersonality, appearance,
    setAppearance, background, setBackground, combatStyle, setCombatStyle, inventory,
    setInventory, specialTalents, setSpecialTalents, enableDouluo, setEnableDouluo,
    innateSoulPower, setInnateSoulPower, soulPower, setSoulPower, isAwakeningStart,
    setIsAwakeningStart, martialSouls, setMartialSouls, setActiveSoulIdx, selectedMods,
    setSelectedMods, modStates, setModStates, pregameBackstory, setPregameBackstory,
    pregameSummary, setPregameSummary, pregameEventUpdates, setPregameEventUpdates,
    pregameButterflies, setPregameButterflies, pregameNpcOverrides, setPregameNpcOverrides,
    summaryCard, setSummaryCard, openingPitch, setOpeningPitch, autoGenerateOpening,
    setAutoGenerateOpening,
  } = draft;
  // Character Creator Presets (save / load / overwrite / delete across sessions)
  const LOCAL_PRESET_KEY = "douluo_creator_presets_v1";
  const [creatorPresets, setCreatorPresets] = useState<CharacterCreatorPresetItem[]>([]);
  const [presetPanelOpen, setPresetPanelOpen] = useState(false);
  const [presetNameInput, setPresetNameInput] = useState("");
  const [presetSaving, setPresetSaving] = useState(false);
  const [presetNotice, setPresetNotice] = useState<string | null>(null);

  const loadLocalFallbackPresets = (): CharacterCreatorPresetItem[] => {
    try {
      const raw = localStorage.getItem(LOCAL_PRESET_KEY);
      const parsed = raw ? JSON.parse(raw) : [];
      return Array.isArray(parsed) ? (parsed as CharacterCreatorPresetItem[]) : [];
    } catch {
      return [];
    }
  };

  const saveLocalFallbackPresets = (items: CharacterCreatorPresetItem[]) => {
    try {
      localStorage.setItem(LOCAL_PRESET_KEY, JSON.stringify(items));
    } catch {
      // ignore
    }
  };

  const refreshCreatorPresets = async () => {
    try {
      const list = await api.listCharacterPresets();
      setCreatorPresets(list);
      saveLocalFallbackPresets(list);
    } catch {
      setCreatorPresets(loadLocalFallbackPresets());
    }
  };

  useEffect(() => {
    void refreshCreatorPresets();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const captureCreatorSnapshot = (): Record<string, unknown> => ({
    version: 1,
    saveName,
    era,
    narrativePov,
    writingStyle,
    startYear,
    currentDate,
    season,
    location,
    selectedEventKey,
    avatarConfig,
    charName,
    title,
    age,
    gender,
    orientation,
    goldCoins,
    personality,
    appearance,
    background,
    combatStyle,
    inventory,
    specialTalents,
    enableDouluo,
    innateSoulPower,
    soulPower,
    isAwakeningStart,
    martialSouls,
    selectedMods,
    modStates,
    pregameBackstory,
    pregameSummary,
    pregameEventUpdates,
    pregameButterflies,
    pregameNpcOverrides,
    summaryCard,
    openingPitch,
    autoGenerateOpening,
  });

  const buildPresetSummary = (): string => {
    const bits: string[] = [];
    if (charName.trim()) bits.push(charName.trim());
    if (martialSouls.length > 0) {
      bits.push(martialSouls.map((m) => m.name).filter(Boolean).join("+"));
    } else {
      bits.push("无武魂");
    }
    if (enableDouluo) bits.push(`魂力Lv.${soulPower}`);
    if (selectedMods.length > 0) {
      const modLabels = selectedMods.map((id) => {
        const m = availableMods.find((x) => x.id === id);
        return m?.short_name ?? id;
      });
      bits.push(modLabels.join("/"));
    }
    return bits.join(" · ");
  };

  const handleSaveCreatorPreset = async () => {
    const targetName =
      presetNameInput.trim() ||
      charName.trim() ||
      saveName.trim() ||
      `建卡预设 ${new Date().toLocaleTimeString("zh-CN", { hour12: false })}`;
    setPresetSaving(true);
    setPresetNotice(null);
    const snapshot = captureCreatorSnapshot();
    const summary = buildPresetSummary();
    try {
      const saved = await api.saveCharacterPreset({
        name: targetName,
        era,
        summary,
        payload: snapshot,
      });
      setPresetNameInput(saved.name);
      await refreshCreatorPresets();
      setPresetNotice(`✓ 已保存建卡预设「${saved.name}」（全 4 步设定、武魂、魂环与 MOD 配置均已存档）`);
    } catch {
      // Seamless localStorage fallback if backend hasn't been restarted yet
      const localList = loadLocalFallbackPresets();
      const nowIso = new Date().toISOString();
      const existing = localList.find((x) => x.name === targetName);
      const item: CharacterCreatorPresetItem = {
        id: existing ? existing.id : -Date.now(),
        name: targetName,
        era,
        summary,
        payload: snapshot,
        created_at: existing?.created_at ?? nowIso,
        updated_at: nowIso,
      };
      const next = [item, ...localList.filter((x) => x.name !== targetName)];
      saveLocalFallbackPresets(next);
      setCreatorPresets(next);
      setPresetNameInput(targetName);
      setPresetNotice(`✓ 已保存建卡预设「${targetName}」至浏览器本地（重启后端后可同步至数据库）`);
    } finally {
      setPresetSaving(false);
    }
  };

  const handleApplyCreatorPreset = (preset: CharacterCreatorPresetItem) => {
    const p = (preset.payload ?? {}) as Record<string, unknown>;
    if (typeof p.saveName === "string") setSaveName(p.saveName);
    if (p.era === "douluo_1" || p.era === "douluo_2" || p.era === "douluo_3") setEra(p.era);
    if (p.narrativePov === "first" || p.narrativePov === "second" || p.narrativePov === "third") {
      setNarrativePov(p.narrativePov);
    }
    if (typeof p.writingStyle === "string") setWritingStyle(p.writingStyle);
    if (typeof p.startYear === "number") setStartYear(p.startYear);
    if (typeof p.currentDate === "string") setCurrentDate(p.currentDate);
    if (typeof p.season === "string") setSeason(p.season);
    if (typeof p.location === "string") setLocation(p.location);
    if (typeof p.selectedEventKey === "string") setSelectedEventKey(p.selectedEventKey);

    if (p.avatarConfig && typeof p.avatarConfig === "object") {
      setAvatarConfig({ ...DEFAULT_AVATAR_CONFIG, ...(p.avatarConfig as Partial<AvatarConfig>) });
    }
    if (typeof p.charName === "string") setCharName(p.charName);
    if (typeof p.title === "string") setTitle(p.title);
    if (typeof p.age === "string") setAge(p.age);
    if (typeof p.gender === "string") setGender(p.gender);
    if (typeof p.orientation === "string") setOrientation(p.orientation);
    if (typeof p.goldCoins === "number") setGoldCoins(p.goldCoins);
    if (typeof p.personality === "string") setPersonality(p.personality);
    if (typeof p.appearance === "string") setAppearance(p.appearance);
    if (typeof p.background === "string") setBackground(p.background);
    if (typeof p.combatStyle === "string") setCombatStyle(p.combatStyle);
    if (p.inventory && typeof p.inventory === "object") {
      const inv = p.inventory as Partial<CategorizedInventory>;
      setInventory({
        soul_tools: Array.isArray(inv.soul_tools) ? structuredClone(inv.soul_tools) : [],
        equipment: Array.isArray(inv.equipment) ? structuredClone(inv.equipment) : [],
        consumables: Array.isArray(inv.consumables) ? structuredClone(inv.consumables) : [],
        tokens: Array.isArray(inv.tokens) ? structuredClone(inv.tokens) : [],
      });
    }
    if (Array.isArray(p.specialTalents)) {
      setSpecialTalents(structuredClone(p.specialTalents as SpecialTalentItem[]));
    }

    if (typeof p.enableDouluo === "boolean") setEnableDouluo(p.enableDouluo);
    if (typeof p.innateSoulPower === "number") setInnateSoulPower(p.innateSoulPower);
    if (typeof p.soulPower === "number") setSoulPower(p.soulPower);
    if (typeof p.isAwakeningStart === "boolean") setIsAwakeningStart(p.isAwakeningStart);
    if (Array.isArray(p.martialSouls)) {
      setMartialSouls(structuredClone(p.martialSouls as MartialSoul[]));
      setActiveSoulIdx(0);
    }
    if (Array.isArray(p.selectedMods)) {
      setSelectedMods(p.selectedMods.map(String));
    }
    if (p.modStates && typeof p.modStates === "object") {
      setModStates(structuredClone(p.modStates as Record<string, Record<string, unknown>>));
    }

    if (typeof p.pregameBackstory === "string") setPregameBackstory(p.pregameBackstory);
    if (typeof p.pregameSummary === "string") setPregameSummary(p.pregameSummary);
    if (Array.isArray(p.pregameEventUpdates)) {
      setPregameEventUpdates(structuredClone(p.pregameEventUpdates as PregameEventUpdate[]));
    }
    if (Array.isArray(p.pregameButterflies)) {
      setPregameButterflies(structuredClone(p.pregameButterflies as PregameButterflyDraft[]));
    }
    if (Array.isArray(p.pregameNpcOverrides)) {
      setPregameNpcOverrides(structuredClone(p.pregameNpcOverrides as PregameNpcOverride[]));
    }
    if (typeof p.summaryCard === "string") setSummaryCard(p.summaryCard);
    if (typeof p.openingPitch === "string") setOpeningPitch(p.openingPitch);
    if (typeof p.autoGenerateOpening === "boolean") setAutoGenerateOpening(p.autoGenerateOpening);

    setPresetNameInput(preset.name);
    setPresetNotice(`✓ 已载入建卡预设「${preset.name}」，可自由微调后直接建档！`);
    setPresetPanelOpen(false);
  };

  const handleDeleteCreatorPreset = async (preset: CharacterCreatorPresetItem) => {
    try {
      if (preset.id > 0) {
        await api.deleteCharacterPreset(preset.id);
      }
    } catch {
      // ignore remote error, still update local list
    }
    const next = creatorPresets.filter((x) => x.id !== preset.id);
    setCreatorPresets(next);
    saveLocalFallbackPresets(next);
    setPresetNotice(`已删除建卡预设「${preset.name}」`);
  };

  return {
    creatorPresets, presetPanelOpen, setPresetPanelOpen, presetNameInput, setPresetNameInput,
    presetSaving, presetNotice, setPresetNotice, refreshCreatorPresets, handleSaveCreatorPreset,
    handleApplyCreatorPreset, handleDeleteCreatorPreset,
  };
}

import { api } from "../../../api/client.ts";
import type { CharacterDraft } from "./useCharacterDraft.ts";
import { buildAdventure, buildDraftCharacter, type CharacterCreatorWizardProps } from "./payload.ts";

export function openingActions(draft: CharacterDraft, onSubmitCreate: CharacterCreatorWizardProps["onSubmitCreate"]) {
  const {
    era, startYear, currentDate, location, setTitle, age, setAge, setPersonality, setAppearance,
    background, setBackground, setCombatStyle, setInventory, setSpecialTalents, isAwakeningStart,
    setMartialSouls, selectedMods, setModStates, pregameBackstory, setDeducingButterflies,
    setPregameSummary, setPregameEventUpdates, pregameButterflies, setPregameButterflies,
    setPregameNpcOverrides, setSummaryCard, openingPitch, setOpeningPitch, setRegenPitching,
    setExpanding, setExpandNote, setCreating,
  } = draft;
  const handleDeduceButterflies = async () => {
    setDeducingButterflies(true);
    setExpandNote(null);
    try {
      const character = buildDraftCharacter(draft);
      const res = await api.deducePregameButterflies({
        era,
        start_year: startYear || null,
        start_date: currentDate,
        start_location: location,
        pregame_backstory: pregameBackstory.trim() || background.trim(),
        character,
        enabled_mods: selectedMods,
      });
      setPregameSummary(res.summary);
      setPregameEventUpdates(res.event_updates);
      setPregameButterflies(res.butterflies);
      setPregameNpcOverrides(res.npc_overrides);
      if (res.mod_state_overrides && Object.keys(res.mod_state_overrides).length > 0) {
        setModStates((prev) => {
          const next = { ...prev };
          for (const [mid, ov] of Object.entries(res.mod_state_overrides ?? {})) {
            next[mid] = { ...(prev[mid] ?? {}), ...ov };
          }
          return next;
        });
      }
      const modOvCount = Object.keys(res.mod_state_overrides ?? {}).length;
      setExpandNote(
        res.has_butterflies
          ? `🦋 推演完成：${res.butterflies.length} 条开局真相、${res.event_updates.length} 个改写节点、${res.npc_overrides.length} 位人物变故${modOvCount > 0 ? `，已同步补完 ${modOvCount} 项 MOD 人物档案` : ""}。`
          : modOvCount > 0
            ? `已按开局年份自动补完 ${modOvCount} 项 MOD 人物基准档案。`
            : "未检测到显著改变原著历史的前史干预，将按既定历史开局。",
      );
    } catch (err) {
      setExpandNote(err instanceof Error ? `推演失败：${err.message}` : "推演失败");
    } finally {
      setDeducingButterflies(false);
    }
  };

  const handleAiExpand = async () => {
    setExpanding(true);
    setExpandNote(null);
    try {
      const character = buildDraftCharacter(draft);
      const res = await api.expandCharacter({
        era,
        start_year: startYear || null,
        start_date: currentDate,
        start_location: location,
        pregame_backstory: pregameBackstory.trim(),
        pregame_butterflies: pregameButterflies.map((b) => b.world_truth),
        is_awakening_start: isAwakeningStart,
        enabled_mods: selectedMods,
        character,
      });
      if (res.character.title) setTitle(res.character.title);
      if (res.character.profile) {
        const p = res.character.profile;
        if (p.age !== null && !age.trim()) setAge(String(p.age));
        if (p.personality) setPersonality(p.personality);
        if (p.appearance) setAppearance(p.appearance);
        if (p.background) setBackground(p.background);
        if (p.combat_style) setCombatStyle(p.combat_style);
      }
      if (res.character.douluo_state?.martial_souls?.length) {
        setMartialSouls(res.character.douluo_state.martial_souls);
      }
      if (res.character.categorized_inventory) {
        setInventory(res.character.categorized_inventory);
      }
      if (Array.isArray(res.character.special_talents)) {
        setSpecialTalents(res.character.special_talents);
      }
      setSummaryCard(res.summary_card);
      if (res.opening_pitch) setOpeningPitch(res.opening_pitch);
      setExpandNote(res.notes);
    } catch (err) {
      setExpandNote(err instanceof Error ? `扩写失败：${err.message}` : "扩写失败");
    } finally {
      setExpanding(false);
    }
  };

  const handleRegeneratePitch = async () => {
    setRegenPitching(true);
    try {
      const character = buildDraftCharacter(draft);
      const res = await api.regenerateOpeningPitch({
        era,
        start_year: startYear || null,
        start_date: currentDate,
        start_location: location,
        pregame_backstory: pregameBackstory.trim(),
        pregame_butterflies: pregameButterflies.map((b) => b.world_truth),
        character,
        previous_pitch: openingPitch,
      });
      setOpeningPitch(res.opening_pitch);
    } catch (err) {
      setExpandNote(err instanceof Error ? err.message : "开篇生成失败");
    } finally {
      setRegenPitching(false);
    }
  };

  const handleFinalSubmit = async () => {
    setCreating(true);
    try {
      await onSubmitCreate(buildAdventure(draft));
    } catch (err) {
      setExpandNote(err instanceof Error ? err.message : "创建失败，请重试");
    } finally {
      setCreating(false);
    }
  };

  return {
    handleDeduceButterflies, handleAiExpand, handleRegeneratePitch, handleFinalSubmit,
  };
}

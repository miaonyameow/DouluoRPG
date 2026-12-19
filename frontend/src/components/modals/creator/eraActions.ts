import { getFrontendMod } from "../../../mods/registry";
import { ERA_META, detectAwakeningTimeline } from "./rules.ts";
import type { EraType, ModManifest, TimelineCatalogItem } from "../../../api/client.ts";
import type { CharacterDraft } from "./useCharacterDraft.ts";

export function eraActions(draft: CharacterDraft) {
  const {
    availableMods, setEra, setNarrativePov, setWritingStyle, setStartYear, currentDate,
    setCurrentDate, setSeason, setLocation, setSelectedEventKey, setEnableDouluo,
    setInnateSoulPower, setSoulPower, setIsAwakeningStart, setMartialSouls, setActiveSoulIdx,
    selectedMods, setSelectedMods, setModStates, setModNotice, setPendingSoftMod,
  } = draft;
  const handleEraChange = (nextEra: EraType) => {
    setEra(nextEra);
    const meta = ERA_META[nextEra];
    setStartYear(meta.defaultYear);
    setCurrentDate(meta.defaultDate);
    setLocation(meta.defaultLoc);
    setSelectedEventKey("");
    setIsAwakeningStart(nextEra === "douluo_1" || nextEra === "douluo_3");
  };

  const handlePickTimelineEvent = (ev: TimelineCatalogItem) => {
    setSelectedEventKey(ev.event_key);
    if (ev.year) setStartYear(ev.year);
    setCurrentDate(ev.scheduled_time || (ev.year ? `斗罗历${ev.year}年` : currentDate));
    if (ev.season) setSeason(ev.season);
    if (ev.location) setLocation(ev.location.split("/")[0].trim());
    setIsAwakeningStart(detectAwakeningTimeline(ev.event_key, ev.title));
  };

  const applyModEnable = (mod: ModManifest) => {
    setPendingSoftMod(null);
    setSelectedMods((prev) => [...prev, mod.id]);
    setModStates((prev) => ({
      ...prev,
      [mod.id]: prev[mod.id] ?? structuredClone(mod.default_state),
    }));

    const notes: string[] = [];
    if (mod.recommended_pov) {
      setNarrativePov(mod.recommended_pov);
      notes.push(`已推荐切换为「${mod.recommended_pov === "third" ? "第三人称" : mod.recommended_pov === "first" ? "第一人称" : "第二人称"}」（可随时修改）`);
    }
    if (mod.recommended_writing_style) {
      setWritingStyle(mod.recommended_writing_style);
      notes.push("已推荐切换为匹配文风（可随时修改）");
    }

    const binding = mod.douluo_binding;
    if (binding) {
      setEnableDouluo(binding.enable_douluo);
      if (binding.default_soul_power != null) {
        setSoulPower(binding.default_soul_power);
        notes.push(`初始魂力已按 MOD 绑定默认设为 ${binding.default_soul_power} 级`);
      }
      if (binding.default_innate_soul_power != null) {
        setInnateSoulPower(binding.default_innate_soul_power);
      }
    }

    const feMod = getFrontendMod(mod.id);
    if ((binding?.locks_martial_souls || feMod?.locksMartialSouls) && feMod?.getSignatureMartialSouls) {
      setEnableDouluo(true);
      setMartialSouls(feMod.getSignatureMartialSouls());
      setActiveSoulIdx(0);
      notes.push("已自动绑定该 MOD 专属双生武魂");
    }
    if (notes.length > 0) {
      setModNotice(`✦ 已勾选「${mod.short_name || mod.name}」：${notes.join("；")}`);
    }
  };

  const toggleModSelection = (mod: ModManifest) => {
    setModNotice(null);
    setPendingSoftMod(null);
    const already = selectedMods.includes(mod.id);
    if (already) {
      const user = availableMods.find(m=>selectedMods.includes(m.id) && m.requires?.[mod.id]);
      if(user) return setModNotice("请先取消依赖此项的「"+user.name+"」");
      setSelectedMods((prev) => prev.filter((id) => id !== mod.id));
      return;
    }
    const missing = Object.keys(mod.requires??{}).find(id=>!selectedMods.includes(id));
    if(missing) return setModNotice("请先选择前置 MOD · "+missing);
    const hardConflict = selectedMods.find(id=>mod.conflicts_with.includes(id)||availableMods.find(m=>m.id===id)?.conflicts_with.includes(mod.id));
    if (hardConflict) {
      const otherName = availableMods.find((m) => m.id === hardConflict)?.name ?? hardConflict;
      setModNotice(`⛔ MOD「${mod.name}」与已选的「${otherName}」存在严格互斥冲突，请先取消后者。`);
      return;
    }
    const softConflicts = (mod.soft_conflicts_with ?? []).filter((cid) => selectedMods.includes(cid));
    if (softConflicts.length > 0) {
      setPendingSoftMod({
        mod,
        conflicts: softConflicts.map((cid) => ({
          name: availableMods.find((m) => m.id === cid)?.name ?? cid,
          note: mod.conflict_notes?.[cid] ?? "两者机制或风格可能存在冲突，同时启用可能影响体验。",
        })),
      });
      return;
    }
    applyModEnable(mod);
  };

  return {
    handleEraChange, handlePickTimelineEvent, applyModEnable, toggleModSelection,
  };
}

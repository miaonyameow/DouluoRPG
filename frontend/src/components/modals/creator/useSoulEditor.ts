import { useMemo } from "react";
import { ringColorFromAge } from "../../left-panel/recordUtils.ts";
import { QUALITY_LABEL_MAP } from "./rules.ts";
import type { MartialSoul, MartialSoulCatalogItem, QualityGrade, SoulRing } from "../../../api/client.ts";
import type { CharacterDraft } from "./useCharacterDraft.ts";

export function useSoulEditor(draft: CharacterDraft) {
  const {
    era, setMartialSouls, activeSoulIdx, setActiveSoulIdx, msCatalog, msSearch, msQualityFilter,
    msEraOnly,
  } = draft;
  const filteredMsCatalog = useMemo(() => {
    const q = msSearch.trim().toLowerCase();
    return msCatalog.filter((item) => {
      if (msEraOnly && item.era_tags.length > 0 && !item.era_tags.includes(era)) return false;
      if (msQualityFilter !== "all" && item.quality_grade !== msQualityFilter) return false;
      if (q) {
        const hay = [
          item.name,
          item.type,
          item.traits,
          item.description,
          item.attributes.join(" "),
          item.notable_users.join(" "),
        ]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [msCatalog, msSearch, msQualityFilter, msEraOnly, era]);

  const applyCatalogSoul = (item: MartialSoulCatalogItem, mode: "replace" | "append") => {
    const built: MartialSoul = {
      name: item.name,
      type: item.type,
      quality_grade: item.quality_grade,
      quality_label: item.quality_label,
      attributes: [...item.attributes],
      traits: item.traits,
      description: item.description,
      ringless: item.ringless_default,
      rings: [],
      innate_skills: [],
    };
    if (mode === "append") {
      setMartialSouls((prev) => {
        const next = [...prev, built];
        setActiveSoulIdx(next.length - 1);
        return next;
      });
    } else {
      setMartialSouls((prev) => {
        if (prev.length === 0) {
          setActiveSoulIdx(0);
          return [built];
        }
        return prev.map((ms, i) => (i === activeSoulIdx ? built : ms));
      });
    }
  };

  const updateActiveSoul = (patch: Partial<MartialSoul>) => {
    setMartialSouls((prev) =>
      prev.map((ms, i) => {
        if (i !== activeSoulIdx) return ms;
        const next = { ...ms, ...patch };
        if (patch.quality_grade) {
          next.quality_label = QUALITY_LABEL_MAP[patch.quality_grade];
        }
        return next;
      }),
    );
  };

  const updateActiveSoulRings = (updater: (rings: SoulRing[]) => SoulRing[]) => {
    setMartialSouls((prev) =>
      prev.map((ms, i) => {
        if (i !== activeSoulIdx) return ms;
        const updated = updater(ms.rings ?? []).map((r, idx) => ({ ...r, index: idx + 1 }));
        return { ...ms, rings: updated };
      }),
    );
  };

  const addRingSlotToActiveSoul = () => {
    updateActiveSoulRings((rings) => {
      if (rings.length >= 9) return rings;
      return [
        ...rings,
        {
          index: rings.length + 1,
          age: 0,
          color: "auto",
          source: "",
          skill_name: "",
          skill_desc: "",
        },
      ];
    });
  };

  const prefillRingSlotsForLevel = (count: number) => {
    const target = Math.max(0, Math.min(9, count));
    updateActiveSoulRings((rings) => {
      if (rings.length >= target) return rings;
      const extra: SoulRing[] = [];
      for (let i = rings.length; i < target; i++) {
        extra.push({
          index: i + 1,
          age: 0,
          color: "auto",
          source: "",
          skill_name: "",
          skill_desc: "",
        });
      }
      return [...rings, ...extra];
    });
  };

  const updateRingAt = (ringIdx: number, patch: Partial<SoulRing>) => {
    updateActiveSoulRings((rings) =>
      rings.map((r, idx) => {
        if (idx !== ringIdx) return r;
        const next = { ...r, ...patch };
        if (patch.age !== undefined) {
          if (patch.age >= 10) {
            next.color = ringColorFromAge(patch.age);
          }
        } else if (patch.color !== undefined) {
          if (patch.color === "auto") {
            next.age = 0;
          } else if (next.age >= 10 && ringColorFromAge(next.age) !== patch.color) {
            // Color manually changed to a tier that conflicts with old age -> reset age so AI picks matching age
            next.age = 0;
          }
        }
        return next;
      }),
    );
  };

  const removeRingAt = (ringIdx: number) => {
    updateActiveSoulRings((rings) => rings.filter((_, idx) => idx !== ringIdx));
  };

  const addBlankSoul = () => {
    setMartialSouls((prev) => {
      const next = [
        ...prev,
        {
          name: `自定义武魂${prev.length + 1}`,
          type: "强攻系器武魂",
          quality_grade: "B" as QualityGrade,
          quality_label: "高级武魂",
          attributes: [],
          traits: "",
          description: "",
          ringless: false,
          rings: [],
          innate_skills: [],
        },
      ];
      setActiveSoulIdx(next.length - 1);
      return next;
    });
  };

  const removeSoulAt = (idx: number) => {
    setMartialSouls((prev) => {
      const next = prev.filter((_, i) => i !== idx);
      setActiveSoulIdx(Math.max(0, Math.min(activeSoulIdx, next.length - 1)));
      return next;
    });
  };

  return {
    filteredMsCatalog, applyCatalogSoul, updateActiveSoul, updateActiveSoulRings,
    addRingSlotToActiveSoul, prefillRingSlotsForLevel, updateRingAt, removeRingAt, addBlankSoul,
    removeSoulAt,
  };
}

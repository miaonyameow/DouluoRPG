import type { SpecialTalentCatalogItem } from "../../../api/client.ts";
import type { CharacterDraft } from "./useCharacterDraft.ts";

export function profileActions(draft: CharacterDraft) {
  const {
    setInventory, itemKind, itemName, setItemName, itemSub, setItemSub, itemQty, setItemQty,
    itemDesc, setItemDesc, setSpecialTalents, customTalName, setCustomTalName, customTalCat,
    customTalSource, setCustomTalSource, customTalDesc, setCustomTalDesc,
  } = draft;
  const handleAddItem = () => {
    const trimmed = itemName.trim();
    if (!trimmed) return;
    setInventory((prev) => {
      const next = structuredClone(prev);
      if (itemKind === "soul_tools") {
        next.soul_tools.push({ name: trimmed, tier: itemSub.trim() || "一阶", effect: itemDesc.trim(), cost: "" });
      } else if (itemKind === "equipment") {
        next.equipment.push({ name: trimmed, grade: itemSub.trim() || "精良", effect: itemDesc.trim() });
      } else if (itemKind === "consumables") {
        next.consumables.push({ name: trimmed, quantity: Math.max(1, itemQty), desc: itemDesc.trim() });
      } else {
        next.tokens.push({ name: trimmed, origin: itemSub.trim(), desc: itemDesc.trim() });
      }
      return next;
    });
    setItemName("");
    setItemSub("");
    setItemQty(1);
    setItemDesc("");
  };

  const togglePresetTalent = (t: SpecialTalentCatalogItem) => {
    setSpecialTalents((prev) => {
      if (prev.some((x) => x.name === t.name)) {
        return prev.filter((x) => x.name !== t.name);
      }
      return [
        ...prev,
        { name: t.name, category: t.category, grade: t.grade, source: t.source, desc: t.desc },
      ];
    });
  };

  const handleAddCustomTalent = () => {
    if (!customTalName.trim()) return;
    setSpecialTalents((prev) => [
      ...prev.filter((x) => x.name !== customTalName.trim()),
      {
        name: customTalName.trim(),
        category: customTalCat,
        grade: "A",
        source: customTalSource.trim(),
        desc: customTalDesc.trim(),
      },
    ]);
    setCustomTalName("");
    setCustomTalSource("");
    setCustomTalDesc("");
  };

  return {
    handleAddItem, togglePresetTalent, handleAddCustomTalent,
  };
}

import { PixelBox } from "../../pixel/PixelBox";
import type { CreatorModel } from "./useCreator.ts";

export function StartingItems({ model }: { model: CreatorModel }) {
  const {
    setStep, inventory, setInventory, specialTalents, setSpecialTalents,
  } = model;

  return (
    <PixelBox variant="subtle" className="p-2.5 space-y-2 border-px-gold/50">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="font-bold text-px-gold">
          初始物品与天赋
        </div>
        <button
          type="button"
          onClick={() => setStep(2)}
          className="text-[11px] text-px-gold hover:underline"
        >
          ← 返回第 2 步增改
        </button>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px]">
        {/* Inventory summary */}
        <div className="p-2 bg-px-bg border border-px-border space-y-1">
          <div className="font-bold text-px-text">
            初始物品（
            {inventory.soul_tools.length +
              inventory.equipment.length +
              inventory.consumables.length +
              inventory.tokens.length}{" "}
            件）
          </div>
          {inventory.soul_tools.length +
            inventory.equipment.length +
            inventory.consumables.length +
            inventory.tokens.length ===
          0 ? (
            <div className="text-px-muted">
              建档时自动配发物品
            </div>
          ) : (
            <div className="space-y-1">
              {inventory.soul_tools.map((it, i) => (
                <div key={`st-${i}`} className="flex items-start justify-between gap-1.5">
                  <span>
                    <strong className="text-px-accent">[魂导器]</strong> {it.name}
                    {it.tier ? `(${it.tier})` : ""}
                    {it.effect ? `：${it.effect}` : ""}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setInventory((prev) => ({
                        ...prev,
                        soul_tools: prev.soul_tools.filter((_, idx) => idx !== i),
                      }))
                    }
                    className="text-px-danger shrink-0"
                  >
                    ✕
                  </button>
                </div>
              ))}
              {inventory.equipment.map((it, i) => (
                <div key={`eq-${i}`} className="flex items-start justify-between gap-1.5">
                  <span>
                    <strong className="text-px-gold">[装备]</strong> {it.name}
                    {it.effect ? `：${it.effect}` : ""}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setInventory((prev) => ({
                        ...prev,
                        equipment: prev.equipment.filter((_, idx) => idx !== i),
                      }))
                    }
                    className="text-px-danger shrink-0"
                  >
                    ✕
                  </button>
                </div>
              ))}
              {inventory.consumables.map((it, i) => (
                <div key={`co-${i}`} className="flex items-start justify-between gap-1.5">
                  <span>
                    <strong className="text-px-ok">[消耗品]</strong> {it.name}×{it.quantity}
                    {it.desc ? `：${it.desc}` : ""}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setInventory((prev) => ({
                        ...prev,
                        consumables: prev.consumables.filter((_, idx) => idx !== i),
                      }))
                    }
                    className="text-px-danger shrink-0"
                  >
                    ✕
                  </button>
                </div>
              ))}
              {inventory.tokens.map((it, i) => (
                <div key={`tk-${i}`} className="flex items-start justify-between gap-1.5">
                  <span>
                    <strong className="text-px-muted">[信物]</strong> {it.name}
                    {it.desc ? `：${it.desc}` : ""}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setInventory((prev) => ({
                        ...prev,
                        tokens: prev.tokens.filter((_, idx) => idx !== i),
                      }))
                    }
                    className="text-px-danger shrink-0"
                  >
                    ✕
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Talents summary */}
        <div className="p-2 bg-px-bg border border-px-border space-y-1">
          <div className="font-bold text-px-text">特殊天赋（{specialTalents.length} 项）</div>
          {specialTalents.length === 0 ? (
            <div className="text-px-muted">
              可用 AI 补全天赋
            </div>
          ) : (
            <div className="space-y-1">
              {specialTalents.map((t, i) => (
                <div key={`tal-${i}`} className="flex items-start justify-between gap-1.5">
                  <span>
                    <strong className="text-px-gold">[{t.category}]</strong> {t.name}
                    {t.desc ? `：${t.desc}` : ""}
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setSpecialTalents((prev) => prev.filter((_, idx) => idx !== i))
                    }
                    className="text-px-danger shrink-0"
                  >
                    ✕
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </PixelBox>
  );
}

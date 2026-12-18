import { RingSeal } from "../../left-panel/SoulRecords";
import { PixelButton } from "../../pixel/PixelButton";
import { RING_COLOR_OPTIONS } from "./rules.ts";
import type { RingColorDraft } from "../../../api/client.ts";
import type { CreatorModel } from "./useCreator.ts";

export function RingEditor({ model }: { model: CreatorModel }) {
  const {
    soulPower, activeSoulIdx, expectedRings, activeSoul, updateActiveSoulRings,
    addRingSlotToActiveSoul, prefillRingSlotsForLevel, updateRingAt, removeRingAt,
  } = model;

  return (
    <div className="pt-2 border-t border-px-border/80 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="font-bold text-px-gold">
            初始魂环 · {activeSoul.rings.length} 枚
          </div>
          <div className="text-[11px] text-px-muted">
            支持全部留空（完全由 AI 自动生成配套魂环）、只填颜色或只填年限（来源魂兽与魂技由 AI 自动扩写），或全部手动填写（AI 严格保留）
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {expectedRings > 0 && activeSoul.rings.length < expectedRings && (
            <PixelButton
              type="button"
              size="sm"
              variant="secondary"
              onClick={() => prefillRingSlotsForLevel(expectedRings)}
            >
              按 Lv.{soulPower} 预填 {expectedRings} 个环槽
            </PixelButton>
          )}
          {activeSoul.rings.length < 9 && (
            <PixelButton
              type="button"
              size="sm"
              variant="secondary"
              onClick={addRingSlotToActiveSoul}
            >
              + 添加魂环
            </PixelButton>
          )}
          {activeSoul.rings.length > 0 && (
            <button
              type="button"
              onClick={() => updateActiveSoulRings(() => [])}
              className="px-2 py-1 text-[11px] border border-px-danger/70 text-px-danger hover:bg-px-danger/10"
            >
              清空
            </button>
          )}
        </div>
      </div>

      {activeSoul.rings.length === 0 ? (
        <div className="p-2 bg-px-panel/60 border border-dashed border-px-border text-[11px] text-px-muted">
          {activeSoulIdx === 0 ? "留空将自动为主武魂配环" : "其他武魂需手动配环"}
        </div>
      ) : (
        <div className="space-y-2">
          {activeSoul.rings.map((ring, rIdx) => {
            return (
              <div
                key={rIdx}
                className="p-2 bg-px-panel border border-px-border space-y-1.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <RingSeal index={rIdx+1} color={ring.color} age={ring.age}/>
                    <span className="text-sm text-px-gold">
                      {rIdx === 6 ? "武魂真身位" : ring.skill_name || "第 "+(rIdx+1)+" 魂环"}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => removeRingAt(rIdx)}
                    className="text-[11px] text-px-danger hover:underline"
                  >
                    移除
                  </button>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-1.5">
                  <label className="block">
                    <span className="text-[10px] text-px-muted">魂环颜色（可选）</span>
                    <select
                      value={ring.color}
                      onChange={(e) =>
                        updateRingAt(rIdx, {
                          color: e.target.value as RingColorDraft,
                        })
                      }
                      className="pixel-input w-full mt-0.5 px-1.5 py-1 text-[11px]"
                    >
                      {RING_COLOR_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="block">
                    <span className="text-[10px] text-px-muted">
                      具体年限（留空由 AI 按颜色补完）
                    </span>
                    <input
                      type="number"
                      min={0}
                      value={ring.age > 0 ? ring.age : ""}
                      onChange={(e) => {
                        const raw = e.target.value.trim();
                        const parsed = raw === "" ? 0 : Math.max(0, Math.floor(Number(raw) || 0));
                        updateRingAt(rIdx, { age: parsed });
                      }}
                      placeholder="如 423 / 留空自动"
                      className="pixel-input w-full mt-0.5 px-2 py-1 text-[11px]"
                    />
                  </label>
                  <label className="block">
                    <span className="text-[10px] text-px-muted">
                      来源魂兽/魂灵（留空由 AI 扩写）
                    </span>
                    <input
                      value={ring.source}
                      onChange={(e) => updateRingAt(rIdx, { source: e.target.value })}
                      placeholder="如：百年曼陀罗蛇"
                      className="pixel-input w-full mt-0.5 px-2 py-1 text-[11px]"
                    />
                  </label>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-1.5">
                  <label className="block">
                    <span className="text-[10px] text-px-muted">
                      魂技名称（留空由 AI 扩写）
                    </span>
                    <input
                      value={ring.skill_name}
                      onChange={(e) =>
                        updateRingAt(rIdx, { skill_name: e.target.value })
                      }
                      placeholder={rIdx === 6 ? "默认：武魂真身" : "如：缠绕 / 剑影分身"}
                      className="pixel-input w-full mt-0.5 px-2 py-1 text-[11px]"
                    />
                  </label>
                  <label className="block sm:col-span-2">
                    <span className="text-[10px] text-px-muted">
                      魂技效果描述（留空由 AI 扩写）
                    </span>
                    <input
                      value={ring.skill_desc}
                      onChange={(e) =>
                        updateRingAt(rIdx, { skill_desc: e.target.value })
                      }
                      placeholder="简述魂技威力、控制/增幅机制或冷却限制..."
                      className="pixel-input w-full mt-0.5 px-2 py-1 text-[11px]"
                    />
                  </label>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

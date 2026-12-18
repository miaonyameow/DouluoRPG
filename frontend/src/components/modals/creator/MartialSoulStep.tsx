import { getFrontendMod } from "../../../mods/registry";
import { PixelBox } from "../../pixel/PixelBox";
import { PixelButton } from "../../pixel/PixelButton";
import { computeTieredMaxMp } from "../../../rules/soulPower.ts";
import { QUALITY_OPTIONS } from "./rules.ts";
import type { QualityGrade } from "../../../api/client.ts";
import type { CreatorModel } from "./useCreator.ts";
import { RingEditor } from "./RingEditor";
import { SoulCatalog } from "./SoulCatalog";

export function MartialSoulStep({ model }: { model: CreatorModel }) {
  const {
    availableMods, setAvatarConfig, setCharName, setTitle, setAge, setGender, setPersonality,
    setAppearance, setBackground, enableDouluo, setEnableDouluo, innateSoulPower,
    setInnateSoulPower, soulPower, setSoulPower, isAwakeningStart, setIsAwakeningStart,
    martialSouls, setMartialSouls, activeSoulIdx, setActiveSoulIdx, selectedMods, modStates,
    setModStates, hideMartialSoulPicker, expectedRings, activeSoul,
    updateActiveSoul, addBlankSoul, removeSoulAt,
  } = model;

  return (
    <div className="space-y-3">
      <PixelBox variant="subtle" className="p-3 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="font-bold text-px-gold">
            {hideMartialSoulPicker ? "专属武魂与魂力" : "武魂与魂力"}
          </div>
          {enableDouluo && (
            <span className="text-[11px] text-px-accent">
              魂力上限 {computeTieredMaxMp(soulPower)}
            </span>
          )}
        </div>

        {hideMartialSoulPicker ? (
          <div className="space-y-2.5">
            <div className="p-2.5 bg-px-bg border border-px-gold/50 text-xs space-y-1">
              <div className="font-bold text-px-gold">
                {martialSouls.map((m) => `「${m.name}」`).join(" & ") || "专属武魂"}
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label className="block">
                <span className="text-px-muted">先天魂力（0–20）</span>
                <input
                  type="number"
                  min={0}
                  max={20}
                  value={innateSoulPower}
                  onChange={(e) => setInnateSoulPower(Math.max(0, Math.min(20, Number(e.target.value) || 0)))}
                  className="pixel-input w-full mt-1 px-2 py-1"
                />
              </label>
              <label className="block">
                <span className="text-px-muted">初始魂力等级（0–100）</span>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={soulPower}
                  onChange={(e) => setSoulPower(Math.max(0, Math.min(100, Number(e.target.value) || 0)))}
                  className="pixel-input w-full mt-1 px-2 py-1"
                />
              </label>
            </div>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              <label className="block">
                <span className="text-px-muted">先天魂力（0–20）</span>
                <input
                  type="number"
                  min={0}
                  max={20}
                  value={innateSoulPower}
                  onChange={(e) => setInnateSoulPower(Math.max(0, Math.min(20, Number(e.target.value) || 0)))}
                  className="pixel-input w-full mt-1 px-2 py-1"
                />
              </label>
              <label className="block">
                <span className="text-px-muted">初始魂力等级（0–100）</span>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={soulPower}
                  onChange={(e) => {
                    const nextSp = Math.max(0, Math.min(100, Number(e.target.value) || 0));
                    setSoulPower(nextSp);
                    // Canonically innate awakening is at most Lv.20; raising above 20 implies non-awakening start
                    if (nextSp > 20 && isAwakeningStart) {
                      setIsAwakeningStart(false);
                    }
                  }}
                  className="pixel-input w-full mt-1 px-2 py-1"
                />
              </label>
              <div className="flex items-end gap-1.5 flex-wrap">
                <PixelButton type="button" size="sm" variant="secondary" onClick={addBlankSoul}>
                  + 添加武魂
                </PixelButton>
              </div>
            </div>

            {/* Awakening-Start Guard & Initial Soul Ring Mode Banner */}
            {soulPower >= 10 && (
              <div className="p-2.5 bg-px-bg border border-px-gold/50 space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="inline-flex items-center gap-2 cursor-pointer text-xs font-bold text-px-text">
                    <input
                      type="checkbox"
                      checked={isAwakeningStart}
                      onChange={(e) => setIsAwakeningStart(e.target.checked)}
                      className="accent-px-gold"
                    />
                    武魂觉醒开局
                  </label>
                  <span className="text-xs text-px-muted">
                    {isAwakeningStart ? "不自动附加魂环" : expectedRings > 0 && "主武魂可配 "+expectedRings+" 环"}
                  </span>
                </div>
              </div>
            )}

            {/* Configured Martial Soul Tabs */}
            <div className="flex flex-wrap gap-1.5 pt-1">
              {martialSouls.map((ms, idx) => (
                <div
                  key={idx}
                  className={`flex items-center gap-1 border px-2 py-1 ${
                    idx === activeSoulIdx
                      ? "border-px-gold bg-px-panel-alt text-px-gold font-bold"
                      : "border-px-border bg-px-bg text-px-muted"
                  }`}
                >
                  <button type="button" onClick={() => setActiveSoulIdx(idx)}>
                    第{idx + 1}武魂：{ms.name || "未命名"} [{ms.quality_grade ?? "B"}]
                  </button>
                  {martialSouls.length > 1 && (
                    <button
                      type="button"
                      onClick={() => removeSoulAt(idx)}
                      className="text-px-danger ml-1"
                    >
                      ✕
                    </button>
                  )}
                </div>
              ))}
            </div>

            {/* Active Martial Soul Editor */}
            {activeSoul && (
              <div className="p-2.5 bg-px-bg border border-px-border space-y-2">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  <label className="block">
                    <span className="text-px-muted">武魂名称 *</span>
                    <input
                      value={activeSoul.name}
                      onChange={(e) => updateActiveSoul({ name: e.target.value })}
                      className="pixel-input w-full mt-1 px-2 py-1"
                    />
                  </label>
                  <label className="block">
                    <span className="text-px-muted">品质分级</span>
                    <select
                      value={activeSoul.quality_grade ?? "B"}
                      onChange={(e) =>
                        updateActiveSoul({ quality_grade: e.target.value as QualityGrade })
                      }
                      className="pixel-input w-full mt-1 px-2 py-1"
                    >
                      {QUALITY_OPTIONS.map((o) => (
                        <option key={o.grade} value={o.grade}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="block">
                    <span className="text-px-muted">武魂类型</span>
                    <input
                      value={activeSoul.type}
                      onChange={(e) => updateActiveSoul({ type: e.target.value })}
                      placeholder="强攻系器武魂"
                      className="pixel-input w-full mt-1 px-2 py-1"
                    />
                  </label>
                  <label className="flex items-end pb-1 gap-1.5 cursor-pointer text-px-muted">
                    <input
                      type="checkbox"
                      checked={activeSoul.ringless}
                      onChange={(e) => updateActiveSoul({ ringless: e.target.checked })}
                      className="accent-px-gold"
                    />
                    无魂环特殊武魂
                  </label>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <label className="block">
                    <span className="text-px-muted">元素/属性标签（逗号分隔）</span>
                    <input
                      value={(activeSoul.attributes ?? []).join("，")}
                      onChange={(e) =>
                        updateActiveSoul({
                          attributes: e.target.value
                            .split(/[,，、\s]+/)
                            .map((s) => s.trim())
                            .filter(Boolean),
                        })
                      }
                      placeholder="例如：极致之冰，毒"
                      className="pixel-input w-full mt-1 px-2 py-1"
                    />
                  </label>
                  <label className="block">
                    <span className="text-px-muted">核心特性</span>
                    <input
                      value={activeSoul.traits ?? ""}
                      onChange={(e) => updateActiveSoul({ traits: e.target.value })}
                      placeholder="一句话描述武魂独特机制..."
                      className="pixel-input w-full mt-1 px-2 py-1"
                    />
                  </label>
                  <label className="block sm:col-span-2">
                    <span className="text-px-muted">武魂描述</span>
                    <textarea
                      rows={2}
                      value={activeSoul.description ?? ""}
                      onChange={(e) => updateActiveSoul({ description: e.target.value })}
                      placeholder="可填写外形、渊源或自创变异设定..."
                      className="pixel-input w-full mt-1 p-2"
                    />
                  </label>
                </div>

                {/* Initial Soul Rings Configurator (unlocked when soulPower > 10 & non-awakening & non-ringless) */}
                {!activeSoul.ringless && !isAwakeningStart && soulPower > 10 && (
                  <RingEditor model={model} />
                )}
              </div>
            )}

            {/* Canonical Martial Soul Database Browser */}
            <SoulCatalog model={model} />
          </>
        )}
      </PixelBox>

      {/* Active MODs Step-3 Configuration Panels */}
      {selectedMods.length > 0 && (
        <div className="space-y-2.5">
          {selectedMods.map((modId) => {
            const manifest = availableMods.find((m) => m.id === modId);
            const CreatorPanel = getFrontendMod(modId)?.CreatorConfigPanel;
            if (!manifest || !CreatorPanel) return null;
            return (
              <CreatorPanel
                key={modId}
                manifest={manifest}
                state={modStates[modId] ?? manifest.default_state}
                onChangeState={(next) =>
                  setModStates((prev) => ({
                    ...prev,
                    [modId]: next,
                  }))
                }
                soulPower={soulPower}
                martialSouls={martialSouls}
                onReplaceMartialSouls={(souls) => {
                  setEnableDouluo(true);
                  setMartialSouls(souls);
                  setActiveSoulIdx(0);
                }}
                onApplyTemplate={(tpl) => {
                  if (tpl.name) setCharName(tpl.name);
                  if (tpl.title) setTitle(tpl.title);
                  if (tpl.gender) {
                    setGender(tpl.gender);
                    if (tpl.gender === "女") setAvatarConfig((p) => ({ ...p, body_type: "feminine" }));
                  }
                  if (tpl.age) setAge(tpl.age);
                  if (tpl.appearance) setAppearance(tpl.appearance);
                  if (tpl.personality) setPersonality(tpl.personality);
                  if (tpl.background) setBackground(tpl.background);
                  if (tpl.soulPower != null) setSoulPower(tpl.soulPower);
                  if (tpl.innateSoulPower != null) setInnateSoulPower(tpl.innateSoulPower);
                  if (tpl.martialSouls) {
                    setMartialSouls(tpl.martialSouls);
                    setActiveSoulIdx(0);
                  }
                }}
              />
            );
          })}
        </div>
      )}
    </div>
  );
}

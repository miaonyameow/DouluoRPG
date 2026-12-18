import { SoulList } from "../../left-panel/SoulRecords";
import { PixelBox } from "../../pixel/PixelBox";
import { PixelButton } from "../../pixel/PixelButton";
import type { CreatorModel } from "./useCreator.ts";
import { StartingItems } from "./StartingItems";

export function OpeningStep({ model }: { model: CreatorModel }) {
  const {
    setStep, personality, setPersonality, appearance, setAppearance, background, setBackground,
    combatStyle, setCombatStyle, enableDouluo, martialSouls, pregameBackstory,
    setPregameBackstory, deducingButterflies, pregameSummary, pregameEventUpdates,
    setPregameEventUpdates, pregameButterflies, setPregameButterflies, pregameNpcOverrides,
    setPregameNpcOverrides, summaryCard, setSummaryCard, openingPitch, setOpeningPitch,
    autoGenerateOpening, setAutoGenerateOpening, regenPitching, expanding, expandNote,
    hideMartialSoulPicker, expectedRings, totalConfiguredRings, handleDeduceButterflies,
    handleAiExpand, handleRegeneratePitch,
  } = model;

  return (
    <div className="space-y-3">
      {/* V0.0.4 Item 13: Pre-Game Backstory Butterfly Deduction & Editable Preview */}
      <PixelBox variant="subtle" className="p-3 space-y-2.5 border-px-gold/40">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-sm font-bold text-px-gold">
              🦋 开局前蝴蝶效应推演（非原作开头节点 / 前史干预）
            </div>
            <div className="text-[11px] text-px-muted mt-0.5">
              若主角在开局前改变过原著人物命运（如提前截胡或击杀关键人物），点击推演后将直接改写开局前的世界背景、事件账本与 NPC 状态
            </div>
          </div>
          <PixelButton
            type="button"
            size="sm"
            variant="primary"
            disabled={deducingButterflies || (!pregameBackstory.trim() && !background.trim())}
            onClick={() => void handleDeduceButterflies()}
          >
            {deducingButterflies ? "🦋 正在推演因果链..." : "🦋 推演开局前蝴蝶效应"}
          </PixelButton>
        </div>

        <textarea
          rows={2}
          value={pregameBackstory}
          onChange={(e) => setPregameBackstory(e.target.value)}
          placeholder="在此补充主角在开局时间节点之前的过往经历（例如：幼时已在圣魂村杀了唐三、提前收服某只十万年魂兽……）"
          className="pixel-input w-full p-2 text-xs"
        />

        {(pregameSummary || pregameButterflies.length > 0 || pregameEventUpdates.length > 0 || pregameNpcOverrides.length > 0) && (
          <div className="space-y-2 pt-1.5 border-t border-px-border">
            {pregameSummary && (
              <div className="p-2 bg-px-bg border border-px-gold/40 text-[11px] text-px-gold">
                {pregameSummary}
              </div>
            )}

            {pregameButterflies.length > 0 && (
              <div className="space-y-1.5">
                <div className="font-bold text-px-gold">
                  开局世界事实（默认常驻，共 {pregameButterflies.length} 条，可直接编辑或删除）：
                </div>
                {pregameButterflies.map((bf, idx) => (
                  <div key={idx} className="p-2 bg-px-bg border border-px-border space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] text-px-gold font-bold">诱因：{bf.cause}</span>
                      <button
                        type="button"
                        onClick={() =>
                          setPregameButterflies((prev) => prev.filter((_, i) => i !== idx))
                        }
                        className="text-[10px] text-px-danger hover:underline"
                      >
                        移除
                      </button>
                    </div>
                    <textarea
                      rows={2}
                      value={bf.world_truth}
                      onChange={(e) =>
                        setPregameButterflies((prev) =>
                          prev.map((x, i) => (i === idx ? { ...x, world_truth: e.target.value } : x)),
                        )
                      }
                      className="pixel-input w-full p-1.5 text-[11px]"
                    />
                  </div>
                ))}
              </div>
            )}

            {pregameEventUpdates.length > 0 && (
              <div className="space-y-1">
                <div className="font-bold text-px-gold">
                  受影响原著节点（{pregameEventUpdates.length} 个）：
                </div>
                {pregameEventUpdates.map((eu, idx) => (
                  <div key={idx} className="p-2 bg-px-bg border border-px-border flex items-start justify-between gap-2">
                    <div className="text-[11px]">
                      <span className="px-1 py-0.2 mr-1 bg-px-gold/10 border border-px-gold/40 text-px-gold text-[10px]">
                        {eu.status === "cancelled" ? "已取消" : "已分歧"}
                      </span>
                      <strong>{eu.title}</strong>：{eu.actual_outcome}
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        setPregameEventUpdates((prev) => prev.filter((_, i) => i !== idx))
                      }
                      className="text-[10px] text-px-danger shrink-0"
                    >
                      移除
                    </button>
                  </div>
                ))}
              </div>
            )}

            {pregameNpcOverrides.length > 0 && (
              <div className="space-y-1">
                <div className="font-bold text-px-gold">
                  开局 NPC 生死/动向覆写（{pregameNpcOverrides.length} 位）：
                </div>
                {pregameNpcOverrides.map((np, idx) => (
                  <div key={idx} className="p-2 bg-px-bg border border-px-border flex items-start justify-between gap-2">
                    <div className="text-[11px]">
                      <strong>{np.name}</strong> [{np.life_status}]
                      {np.current_location ? ` @ ${np.current_location}` : ""}：{np.notes}
                    </div>
                    <button
                      type="button"
                      onClick={() =>
                        setPregameNpcOverrides((prev) => prev.filter((_, i) => i !== idx))
                      }
                      className="text-[10px] text-px-danger shrink-0"
                    >
                      移除
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </PixelBox>

      <PixelBox variant="gold" className="p-3 space-y-2.5 bg-px-panel-alt/60">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3>角色设定与初始物品</h3>
          <PixelButton
            type="button"
            variant="primary"
            disabled={expanding}
            onClick={() => void handleAiExpand()}
          >
            {expanding ? "补全中…" : summaryCard ? "重新补全" : "AI 补全"}
          </PixelButton>
        </div>
        {expandNote && (
          <div className="px-2.5 py-1.5 bg-px-bg border border-px-gold/60 text-[11px] text-px-gold">
            {expandNote}
          </div>
        )}
      </PixelBox>

      {enableDouluo && !hideMartialSoulPicker && (expectedRings > 0 || totalConfiguredRings > 0) && (
        <section>
          <div className="flex items-center justify-between">
            <h3>初始魂环</h3>
            <button type="button" onClick={()=>setStep(3)} className="text-px-gold hover:underline">调整魂环</button>
          </div>
          {totalConfiguredRings === 0
            ? <p className="text-px-muted">建档时自动补齐 {expectedRings} 枚魂环</p>
            : <SoulList souls={martialSouls.filter(s=>s.rings.length>0)}/>}
        </section>
      )}

      {/* Initial Items & Special Talents Preview on Step 4 */}
      <StartingItems model={model} />

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <label className="block">
          <span className="text-px-muted">战斗风格（可直接微调）</span>
          <textarea
            rows={2}
            value={combatStyle}
            onChange={(e) => setCombatStyle(e.target.value)}
            placeholder="点击上方 AI 扩写自动推演，或自行填写..."
            className="pixel-input w-full mt-1 p-2"
          />
        </label>
        <label className="block">
          <span className="text-px-muted">扩写后外貌描写（可微调）</span>
          <textarea
            rows={2}
            value={appearance}
            onChange={(e) => setAppearance(e.target.value)}
            className="pixel-input w-full mt-1 p-2"
          />
        </label>
        <label className="block">
          <span className="text-px-muted">扩写后性格刻画（可微调）</span>
          <textarea
            rows={2}
            value={personality}
            onChange={(e) => setPersonality(e.target.value)}
            className="pixel-input w-full mt-1 p-2"
          />
        </label>
        <label className="block">
          <span className="text-px-muted">扩写后身世背景（可微调）</span>
          <textarea
            rows={2}
            value={background}
            onChange={(e) => setBackground(e.target.value)}
            className="pixel-input w-full mt-1 p-2"
          />
        </label>
      </div>

      {/* Brief Opening Plot Preview & Acceptance (Item 6) */}
      <PixelBox variant="parchment" className="p-3.5 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-sm font-bold text-px-gold">
              开场构思
            </div>
          </div>
          <PixelButton
            type="button"
            size="sm"
            variant="secondary"
            disabled={regenPitching || expanding}
            onClick={() => void handleRegeneratePitch()}
          >
            {regenPitching ? "构思中..." : "↻ 换一个开场"}
          </PixelButton>
        </div>
        <textarea
          rows={3}
          value={openingPitch}
          onChange={(e) => setOpeningPitch(e.target.value)}
          placeholder="填写开场场景，或让 AI 构思"
          className="pixel-input w-full p-2.5 text-sm leading-relaxed"
        />
        <label className="inline-flex items-center gap-2 cursor-pointer text-xs font-bold text-px-text">
          <input
            type="checkbox"
            checked={autoGenerateOpening}
            onChange={(e) => setAutoGenerateOpening(e.target.checked)}
            className="accent-px-gold"
          />
          建档后立即生成开场剧情
        </label>
      </PixelBox>

      <label className="block">
        <span className="text-px-gold font-bold">
          角色档案 · 写入长期设定
        </span>
        <textarea
          rows={8}
          value={summaryCard}
          onChange={(e) => setSummaryCard(e.target.value)}
          placeholder="可自行填写或由 AI 补全"
          className="pixel-input w-full mt-1 p-2.5 leading-relaxed"
        />
      </label>
    </div>
  );
}

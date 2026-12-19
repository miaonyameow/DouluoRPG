import { downloadPlan, resolvePlan } from "../../../mods/plan";
import { Crest } from "../../Journal";
import { ERA_SHORT } from "../../../era";
import { ModDetails } from "../ModDetails";
import { getFrontendMod } from "../../../mods/registry";
import { PixelBox } from "../../pixel/PixelBox";
import { PixelButton } from "../../pixel/PixelButton";
import { ERA_META } from "./rules.ts";
import type { EraType } from "../../../api/client.ts";
import type { CreatorModel } from "./useCreator.ts";

export function EraStep({ model }: { model: CreatorModel }) {
  const {
    availableMods, saveName, setSaveName, era, narrativePov, setNarrativePov, writingStyle,
    setWritingStyle, styleOptions, startYear, setStartYear, currentDate, setCurrentDate, season,
    setSeason, location, setLocation, selectedEventKey, setSelectedEventKey, timelineTier,
    setTimelineTier, timelineItems, selectedMods, modNotice, pendingSoftMod, setPendingSoftMod,
    pregameBackstory, setPregameBackstory, isNonOpeningStart, handleEraChange,
    handlePickTimelineEvent, applyModEnable, toggleModSelection,
  } = model;

  async function importPlan(file: File) {
    try {
      if(file.size>65536) throw new Error("方案文件过大");
      const {ordered,warnings}=resolvePlan(await file.text(),availableMods,era);
      if(!confirm(["替换已选 MOD 并应用推荐设置，保留已有配置。",ordered.map(m=>m.name).join("、"),...warnings].join("\n"))) return;
      model.setSelectedMods([]);
      for(const mod of ordered) applyModEnable(mod);
      model.setModNotice("已应用方案 · "+ordered.map(m=>m.name).join("、"));
    } catch(e) {model.setModNotice(String(e))}
  }
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <label className="block">
          <span className="text-px-muted">存档名称 *</span>
          <input
            type="text"
            value={saveName}
            onChange={(e) => setSaveName(e.target.value)}
            placeholder="例如：林澈·史莱克风云"
            className="pixel-input w-full mt-1 px-2.5 py-1.5 text-sm"
          />
        </label>
        <label className="block">
          <span className="text-px-muted">选择时代</span>
          <select
            value={era}
            onChange={(e) => handleEraChange(e.target.value as EraType)}
            className="pixel-input w-full mt-1 px-2.5 py-1.5 text-sm"
          >
            {(Object.keys(ERA_META) as EraType[]).map((k) => (
              <option key={k} value={k}>
                {ERA_META[k].label}
              </option>
            ))}
          </select>
        </label>
      </div>

      {/* POV & Default Writing Style Preset Selection */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <div className="bg-px-panel border-2 border-px-border p-2.5 space-y-1.5">
          <div className="text-xs font-bold text-px-gold">叙事人称</div>
          <div className="grid grid-cols-3 gap-1.5">
            {(
              [
                ["first", "第一人称（我）"],
                ["second", "第二人称（你）"],
                ["third", "第三人称（他/她）"],
              ] as const
            ).map(([val, label]) => (
              <button
                key={val}
                type="button"
                onClick={() => setNarrativePov(val)}
                className={`py-1.5 px-2 border-2 text-xs font-bold ${
                  narrativePov === val
                    ? "pixel-btn-primary border-px-border"
                    : "bg-px-bg text-px-text border-px-border/50 hover:border-px-gold"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <label className="block bg-px-panel border-2 border-px-border p-2.5 space-y-1.5">
          <span className="text-xs font-bold text-px-gold">默认文风</span>
          <select
            value={writingStyle}
            onChange={(e) => setWritingStyle(e.target.value)}
            className="pixel-input w-full px-2.5 py-1.5 text-xs font-bold"
          >
            {(styleOptions.length > 0
              ? styleOptions
              : [
                  { id: "douluo_canon", name: "经典斗罗原著风", tagline: "热血明快" },
                  { id: "dragon_raja", name: "龙族青春热血吐槽风", tagline: "冷幽默与电影分镜" },
                  { id: "jp_light_novel", name: "日系轻小说细腻日常风", tagline: "轻快灵动" },
                  { id: "webnovel_fast", name: "起点爽文快节奏网文风", tagline: "高密度强钩子" },
                  { id: "western_epic", name: "西幻中世纪冒险史诗风", tagline: "吟游诗人旅途感" },
                ]
            ).map((st) => (
              <option key={st.id} value={st.id}>
                {st.name} — {st.tagline}
              </option>
            ))}
          </select>
        </label>
      </div>

      {/* Step 1: Optional Pluggable MOD Selector */}
      {availableMods.length > 0 && (
        <PixelBox variant="subtle" className="p-3 space-y-2.5 border-px-gold/60">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3>扩展 MOD</h3>
            <label className="cursor-pointer text-xs">导入启用方案
              <input type="file" className="sr-only" accept=".json" onChange={e=>{
                const f=e.target.files?.[0]; e.target.value=""; if(f) void importPlan(f);
              }}/>
            </label>
            {!!selectedMods.length && <button type="button" className="text-xs" onClick={()=>downloadPlan(availableMods.filter(m=>selectedMods.includes(m.id)))}>导出启用方案</button>}
            {selectedMods.length > 0 && (
              <span className="px-2 py-0.5 text-[11px] font-bold bg-px-gold/10 text-px-gold">
                已选 {selectedMods.length} 个 MOD
              </span>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {availableMods.map((mod) => {
              const checked = selectedMods.includes(mod.id);
              const softNames = (mod.soft_conflicts_with ?? []).map(
                (cid) => availableMods.find((m) => m.id === cid)?.short_name ?? cid,
              );
              const eraMismatch = (mod.era_scope?.length ?? 0) > 0 && !mod.era_scope!.includes(era);
              return (
                <div key={mod.id} data-volume={getFrontendMod(mod.id)?.journal?.icon} className={"v-catalog p-2.5 border rounded-md "+(checked
                  ? "border-px-gold bg-px-gold/10" : "border-px-border hover:border-px-highlight")}>
                  <button type="button" aria-pressed={checked} onClick={()=>toggleModSelection(mod)}
                    className="flex items-center gap-2 w-full text-left">
                    <Crest icon={getFrontendMod(mod.id)?.journal?.icon}/>
                    <strong>{mod.short_name || mod.name}</strong>
                    <small className="text-px-muted">{mod.category_label || mod.category}</small>
                    <span className="text-px-gold ml-auto shrink-0">{checked ? "✓ 已选" : "＋ 选择"}</span>
                  </button>
                  {softNames.length>0 && (checked || mod.soft_conflicts_with?.some(id=>selectedMods.includes(id))) && <small className="block text-px-gold">可能冲突 · {softNames.join("、")}</small>}
                  {eraMismatch && <small className="block text-px-danger">适用时代 · {mod.era_scope?.map(key=>ERA_SHORT[key] ?? key).join("、")}</small>}
                  <ModDetails mod={mod}/>
                </div>
              );
            })}
          </div>

          {pendingSoftMod && (
            <div className="p-2.5 bg-px-gold/10 border-2 border-px-gold/40 space-y-2">
              <div className="font-bold text-px-gold">
                ⚠ 提醒：「{pendingSoftMod.mod.name}」与已选 MOD 可能存在冲突：
              </div>
              {pendingSoftMod.conflicts.map((c, idx) => (
                <div key={idx} className="text-[11px] text-px-gold">
                  • <strong>{c.name}</strong>：{c.note}
                </div>
              ))}
              <div className="flex justify-end gap-1.5">
                <PixelButton size="sm" variant="secondary" onClick={() => setPendingSoftMod(null)}>
                  取消
                </PixelButton>
                <PixelButton size="sm" variant="danger" onClick={() => applyModEnable(pendingSoftMod.mod)}>
                  知晓风险，仍要同时启用
                </PixelButton>
              </div>
            </div>
          )}

          {modNotice && (
            <div className="px-2.5 py-1.5 bg-px-bg border border-px-gold/60 text-[11px] text-px-gold">
              {modNotice}
            </div>
          )}
        </PixelBox>
      )}

      <PixelBox variant="subtle" className="p-3 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="font-bold text-px-gold">开局时间与地点</div>
            <details className="hint"><summary aria-label="说明">ⓘ</summary>选择节点会填入年份和地点，此前的原著事件默认已发生。</details>
          </div>
          <div className="flex gap-1">
            <PixelButton
              size="sm"
              variant={timelineTier === "major" ? "primary" : "secondary"}
              onClick={() => setTimelineTier("major")}
            >
              关键大节点
            </PixelButton>
            <PixelButton
              size="sm"
              variant={timelineTier === "all" ? "primary" : "secondary"}
              onClick={() => setTimelineTier("all")}
            >
              含精细小事件
            </PixelButton>
          </div>
        </div>

        <div className="max-h-56 overflow-y-auto space-y-1.5 pr-1">
          {timelineItems.map((ev) => {
            const isSel = selectedEventKey === ev.event_key;
            const isMajor = ev.event_tier === "major";
            return (
              <button
                key={ev.event_key}
                type="button"
                onClick={() => handlePickTimelineEvent(ev)}
                className={`w-full text-left p-2 border transition-colors ${
                  isSel
                    ? "border-px-gold bg-px-panel-alt"
                    : "border-px-border bg-px-bg hover:border-px-highlight"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <div className="flex items-center gap-1.5 min-w-0">
                    <span
                      className={`px-1 py-0.2 text-[9px] font-bold shrink-0 ${
                        isMajor ? "bg-px-gold/10 text-px-gold" : "bg-px-accent/10 text-px-accent border border-px-accent/40"
                      }`}
                    >
                      {isMajor ? "大节点" : "小事件"}
                    </span>
                    <span className="font-bold text-px-text truncate">{ev.title}</span>
                  </div>
                  <span className="text-[11px] text-px-gold shrink-0">{ev.scheduled_time}</span>
                </div>
                <div className="text-[11px] text-px-muted mt-1 line-clamp-2">
                  {ev.location ? `[${ev.location}] ` : ""}
                  {ev.canon_outcome}
                </div>
              </button>
            );
          })}
        </div>

        {/* Custom Year & Location Override */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-2 border-t border-px-border">
          <label className="block">
            <span className="text-px-muted">自定义斗罗历年份</span>
            <input
              type="number"
              value={startYear}
              onChange={(e) => {
                const y = Number(e.target.value) || ERA_META[era].defaultYear;
                setStartYear(y);
                setCurrentDate(`斗罗历${y}年6月`);
                setSelectedEventKey("");
              }}
              className="pixel-input w-full mt-1 px-2 py-1"
            />
          </label>
          <label className="block">
            <span className="text-px-muted">开局显示日期</span>
            <input
              type="text"
              value={currentDate}
              onChange={(e) => setCurrentDate(e.target.value)}
              className="pixel-input w-full mt-1 px-2 py-1"
            />
          </label>
          <label className="block">
            <span className="text-px-muted">开局季节</span>
            <select
              value={season}
              onChange={(e) => setSeason(e.target.value)}
              className="pixel-input w-full mt-1 px-2 py-1"
            >
              <option value="春季">春季</option>
              <option value="夏季">夏季</option>
              <option value="秋季">秋季</option>
              <option value="冬季">冬季</option>
            </select>
          </label>
          <label className="block">
            <span className="text-px-muted">初始地点</span>
            <input
              type="text"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              className="pixel-input w-full mt-1 px-2 py-1"
            />
          </label>
        </div>

        {/* V0.0.4 Item 13: Pregame Backstory & Butterfly Trigger */}
        <div className="pt-2 border-t border-px-border space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="font-bold text-px-gold">
              🦋 角色过往经历 / 开局前史干预（{isNonOpeningStart ? "已选非初始节点，强烈建议填写！" : "选填"}）
            </span>
            <span className="text-[10px] text-px-muted">
              第 ④ 步由后台 AI 自动推演开局前蝴蝶效应
            </span>
          </div>
          <textarea
            rows={2}
            value={pregameBackstory}
            onChange={(e) => setPregameBackstory(e.target.value)}
            placeholder="例如：幼年曾路过圣魂村提前截胡或击杀某位原著人物、提前拜师某位封号斗罗、早已结识某位主角团成员……留空则开局前一切按原著正常发展。"
            className="pixel-input w-full p-2 text-xs"
          />
        </div>
      </PixelBox>
    </div>
  );
}

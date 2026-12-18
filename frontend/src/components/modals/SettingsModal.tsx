import { ModelUsage } from "./ModelUsage";
import { storyStyle } from "../center-stage/storyStyle";
import { Ink } from "../Ink";
import { useEffect, useState } from "react";
import {
  api,
  type AgentRole,
  type ApiProfileItem,
  type CotDepthPreset,
  type NarrativePov,
  type StoryFontSize,
  type WordCountPreset,
} from "../../api/client";
import { useGameStore } from "../../store/gameStore";
import { PixelBox } from "../pixel/PixelBox";
import { PixelButton } from "../pixel/PixelButton";

interface SettingsModalProps {
  open: boolean;
  initialTab?: "general" | "model" | "tools";
  onClose: () => void;
  onOpenPresets: () => void;
  onOpenPromptPreview: () => void;
}

const ROLE_META: Record<AgentRole, { label: string; desc: string }> = {
  default: {
    label: "默认模型",
    desc: "必填。全局模型参数也在此配置，其余 Agent 未单独覆盖时自动继承。",
  },
  narrator: {
    label: "叙事模型",
    desc: "负责正文剧情写作，可独立覆盖温度、最大回复长度、思考预算与流式开关。",
  },
  state_clerk: {
    label: "结算模型",
    desc: "正文结束后结算数值/物品/MOD状态补丁，推荐低温度高速模型。",
  },
  world_director: {
    label: "世界模型",
    desc: "负责蝴蝶效应推演、开局前史、斗二唐三神界监视与评价诊断。",
  },
  danmaku: {
    label: "弹幕模型",
    desc: "并行生成直播间玩梗弹幕（绝不回灌剧情提示词）。",
  },
};

const WORD_COUNT_OPTIONS: Array<{ key: WordCountPreset; label: string; range: string }> = [
  { key: "compact", label: "短篇", range: "500–800 字" },
  { key: "standard", label: "标准", range: "1000–1600 字" },
  { key: "rich", label: "长篇", range: "1800–2800 字" },
  { key: "epic", label: "超长", range: "3000–4500 字" },
  { key: "custom", label: "自定义", range: "自由设定" },
];

const COT_DEPTH_OPTIONS: Array<{ key: CotDepthPreset; label: string; range: string; desc: string }> = [
  {
    key: "compact",
    label: "精简自检",
    range: "约 240–420 字",
    desc: "4 点快速核验，响应最快，适合轻量模型",
  },
  {
    key: "deep",
    label: "深度推演",
    range: "约 700–1200 字",
    desc: "4 步高密度推演：行为闸门/信息迷雾/在场NPC博弈/演出与红线快检（不复读面板）",
  },
  {
    key: "ultra",
    label: "极致推演",
    range: "约 1300–2100 字",
    desc: "4 步深度展开：强化潜台词博弈、分段场景分镜、光影伏笔与逐招战斗推演",
  },
];

const FONT_SIZE_OPTIONS: Array<{ key: StoryFontSize; label: string }> = [
  { key: "sm", label: "小" },
  { key: "md", label: "中" },
  { key: "lg", label: "大" },
  { key: "xl", label: "特大" },
];

const UI_FONT_SCALE_PRESETS: Array<{ scale: number; label: string }> = [
  { scale: 95, label: "紧凑 95%" },
  { scale: 100, label: "原始 100%" },
  { scale: 115, label: "标准 115%" },
  { scale: 125, label: "大号 125%" },
  { scale: 140, label: "特大 140%" },
];

interface ModelListState {
  loading: boolean;
  models: string[];
  error: string | null;
  filter: string;
  manualMode: boolean;
}

export function SettingsModal({
  open,
  initialTab = "general",
  onClose,
  onOpenPresets,
  onOpenPromptPreview,
}: SettingsModalProps) {
  const {
    saves,
    currentSaveId,
    writingStyles,
    profiles,
    storyPixelFont,
    storyFontSize,
    uiFontScale,
    uiTheme,
    saveProfiles,
    toggleStoryPixelFont,
    setStoryFontSize,
    setUiFontScale,
    toggleUiTheme,
    toggleDanmaku,
    setNarrativePov,
    setWritingStyle,
    setWordCountSettings,
    setCotDepth,
    setDivineWatchEnabled,
  } = useGameStore();

  const [tab, setTab] = useState<"general" | "story" | "model" | "tools">(initialTab);
  const [role,setRole]=useState<AgentRole>("default");
  const [draft, setDraft] = useState<ApiProfileItem[]>([]);
  const [expandedParams, setExpandedParams] = useState<Record<string, boolean>>({});
  const [modelStates, setModelStates] = useState<Record<string, ModelListState>>({});
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const currentSave = saves.find((s) => s.id === currentSaveId);
  const [wcMin, setWcMin] = useState<number>(currentSave?.custom_word_min ?? 1200);
  const [wcMax, setWcMax] = useState<number>(currentSave?.custom_word_max ?? 2000);

  useEffect(() => {
    if (open) {
      setTab(initialTab);
      setRole("default");
      setNotice(null);
    }
  }, [open, initialTab]);

  useEffect(()=>{
    if (!open) return;
    setDraft(profiles.map(p=>({...p,extra_params:{...(p.extra_params ?? {})}})));
    setModelStates({});
  },[open,profiles]);

  useEffect(()=>{
    if (!open) return;
    setWcMin(currentSave?.custom_word_min ?? 1200);
    setWcMax(currentSave?.custom_word_max ?? 2000);
  }, [open,currentSave?.custom_word_min,currentSave?.custom_word_max]);

  if (!open) return null;

  const updateField = (role: AgentRole, patch: Partial<ApiProfileItem>) => {
    setDraft((prev) => prev.map((p) => (p.role === role ? { ...p, ...patch } : p)));
  };

  const updateExtra = (role: AgentRole, key: string, value: unknown) => {
    setDraft((prev) =>
      prev.map((p) => {
        if (p.role !== role) return p;
        const nextExtra = { ...(p.extra_params ?? {}) };
        if (value === undefined || value === "") {
          delete nextExtra[key];
        } else {
          nextExtra[key] = value;
        }
        return { ...p, extra_params: nextExtra };
      }),
    );
  };

  const fetchModelsForRole = async (item: ApiProfileItem) => {
    if (!item.api_key.trim() && !item.base_url.trim() && (!item.has_api_key || item.clear_api_key)) return;
    setModelStates((prev) => ({
      ...prev,
      [item.role]: {
        models: prev[item.role]?.models ?? [],
        filter: prev[item.role]?.filter ?? "",
        manualMode: prev[item.role]?.manualMode ?? false,
        loading: true,
        error: null,
      },
    }));
    try {
      const res = await api.fetchAvailableModels({
        base_url: item.base_url.trim(),
        api_key: item.api_key.trim(),
        use_saved_key: !item.clear_api_key,
        role: item.role,
      });
      setModelStates((prev) => ({
        ...prev,
        [item.role]: {
          loading: false,
          models: res.models,
          error: res.error,
          filter: prev[item.role]?.filter ?? "",
          manualMode: res.models.length === 0,
        },
      }));
    } catch (err) {
      setModelStates((prev) => ({
        ...prev,
        [item.role]: {
          loading: false,
          models: prev[item.role]?.models ?? [],
          error: err instanceof Error ? err.message : "读取模型列表失败",
          filter: prev[item.role]?.filter ?? "",
          manualMode: true,
        },
      }));
    }
  };

  const handleSaveModels = async (test = false) => {
    setSaving(true);
    setNotice(null);
    try {
      await saveProfiles(draft);
      if (test) {
        setNotice("设置已保存，正在测试叙事和结算…");
        try {
          await api.testGeneration();
          setNotice("叙事和结算均已收到回复，可以开始冒险。");
        } catch (error) {
          setNotice(error instanceof Error ? error.message : "连接测试失败");
        }
      } else setNotice("已保存全部模型设置");
    } catch (err) {
      setNotice(err instanceof Error ? `保存失败：${err.message}` : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <PixelBox variant="gold" className="preferences w-full max-w-4xl flex flex-col">
        <header>
          <h2>设置</h2>
          <button aria-label="关闭设置" onClick={onClose}><Ink name="x"/></button>
        </header>
        <nav aria-label="设置分类">
          {([["general","阅读","read"],["story","叙事","feather"],["model","模型","spark"],["tools","工具","tools"]] as const)
            .filter(([key])=>key!=="story" || currentSave)
            .map(([key,name,icon])=><button key={key} aria-current={tab===key?"page":undefined} onClick={()=>setTab(key)}>
              <Ink name={icon}/>{name}
            </button>)}
        </nav>

        {notice && tab==="model" && (
          <div className="px-4 pt-2.5">
            <div className="px-3 py-2 text-xs bg-px-ok/10 border border-px-ok/40 text-px-ok font-bold">
              {notice}
            </div>
          </div>
        )}

        <div key={tab} className="pref-body flex-1 overflow-y-auto text-xs">
          {/* ==================== TAB 1: NARRATIVE & READING ==================== */}
          {tab === "story" && (
            <div className="space-y-4">
              {/* Target Word Count Setting (Item 2) */}
              {currentSave && (
                <PixelBox variant="subtle" className="p-3.5 space-y-2.5 border-px-gold/60">
                  <div>
                    <div className="text-sm font-bold text-px-gold">正文长度</div>
                    <details className="hint"><summary aria-label="说明">ⓘ</summary>控制每回合叙事正文篇幅（立即于下一回合及开场生效；长篇幅建议同步将模型最大回复长度设为 4096+）</details>
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-1.5">
                    {WORD_COUNT_OPTIONS.map((opt) => {
                      const active = (currentSave.target_word_count ?? "standard") === opt.key;
                      return (
                        <button
                          key={opt.key}
                          type="button"
                          title={opt.range} aria-pressed={active} onClick={() => void setWordCountSettings(opt.key, wcMin, wcMax)}
                          className={`p-2 border-2 text-left transition-colors ${
                            active
                              ? "border-px-gold bg-px-panel-alt text-px-text"
                              : "border-px-border bg-px-bg text-px-muted hover:border-px-highlight"
                          }`}
                        >
                          <div className="font-bold text-px-gold text-xs">{opt.label}</div>
                          {active && <div className="text-[10px] mt-0.5">{opt.range}</div>}
                        </button>
                      );
                    })}
                  </div>
                  {(currentSave.target_word_count ?? "standard") === "custom" && (
                    <div className="flex flex-wrap items-end gap-2 pt-1">
                      <label className="block">
                        <span className="text-[11px] text-px-muted">最少字数</span>
                        <input
                          type="number"
                          min={200}
                          max={10000}
                          step={100}
                          value={wcMin}
                          onChange={(e) => setWcMin(Math.max(200, Number(e.target.value) || 800))}
                          className="pixel-input w-28 mt-1 px-2 py-1"
                        />
                      </label>
                      <label className="block">
                        <span className="text-[11px] text-px-muted">最多字数</span>
                        <input
                          type="number"
                          min={300}
                          max={12000}
                          step={100}
                          value={wcMax}
                          onChange={(e) => setWcMax(Math.max(wcMin + 100, Number(e.target.value) || 2000))}
                          className="pixel-input w-28 mt-1 px-2 py-1"
                        />
                      </label>
                      <PixelButton
                        size="sm"
                        variant="primary"
                        onClick={async () => {
                          await setWordCountSettings("custom", wcMin, wcMax);
                          setNotice(`✓ 已将自定义目标字数设为 ${wcMin}–${wcMax} 字`);
                        }}
                      >
                        应用自定义字数
                      </PixelButton>
                    </div>
                  )}
                </PixelBox>
              )}

              {/* Writing CoT Depth Setting */}
              {currentSave && (
                <PixelBox variant="subtle" className="p-3.5 space-y-2.5 border-px-accent/60">
                  <div>
                    <div className="text-sm font-bold text-px-gold">推演深度</div>
                    <details className="hint"><summary aria-label="说明">ⓘ</summary>控制写作前隐藏推演的详实程度（独立存放在折叠日志中，不回灌后续历史上下文，不占后续回合 Token）</details>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                    {COT_DEPTH_OPTIONS.map((opt) => {
                      const active = (currentSave.cot_depth ?? "deep") === opt.key;
                      return (
                        <button
                          key={opt.key}
                          type="button"
                          title={opt.desc}
                          onClick={async () => {
                            await setCotDepth(opt.key);
                            setNotice(`✓ 已切换思维链深度为「${opt.label}」（下一回合生效）`);
                          }}
                          className={`p-2.5 border-2 text-left transition-colors ${
                            active
                              ? "border-px-gold bg-px-panel-alt text-px-text"
                              : "border-px-border bg-px-bg text-px-muted hover:border-px-highlight"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-bold text-px-gold text-xs">{opt.label}</span>
                            <span className="text-[10px] text-px-accent">{opt.range}</span>
                          </div>
                          
                        </button>
                      );
                    })}
                  </div>
                </PixelBox>
              )}

              {/* POV & Writing Style */}
              {currentSave && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <PixelBox variant="subtle" className="p-3 space-y-2">
                    <div className="font-bold text-px-gold">叙事人称</div>
                    <div className="grid grid-cols-3 gap-1.5">
                      {(
                        [
                          ["first", "第一人称 (我)"],
                          ["second", "第二人称 (你)"],
                          ["third", "第三人称 (他/她)"],
                        ] as Array<[NarrativePov, string]>
                      ).map(([val, label]) => (
                        <button
                          key={val}
                          type="button"
                          onClick={() => void setNarrativePov(val)}
                          className={`py-1.5 px-2 border-2 font-bold ${
                            currentSave.narrative_pov === val
                              ? "pixel-btn-primary border-px-border"
                              : "bg-px-bg text-px-text border-px-border/60 hover:border-px-gold"
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </PixelBox>

                  <PixelBox variant="subtle" className="p-3 space-y-2">
                    <div className="font-bold text-px-gold">内置文风预设</div>
                    <select
                      value={currentSave.writing_style || "douluo_canon"}
                      onChange={(e) => void setWritingStyle(e.target.value)}
                      className="pixel-input w-full px-2.5 py-1.5 text-xs font-bold"
                    >
                      {(writingStyles.length > 0
                        ? writingStyles
                        : [
                            { id: "douluo_canon", name: "经典斗罗原著风" },
                            { id: "dragon_raja", name: "龙族青春热血吐槽风" },
                            { id: "jp_light_novel", name: "日系轻小说细腻日常风" },
                            { id: "webnovel_fast", name: "起点爽文快节奏网文风" },
                            { id: "western_epic", name: "西幻中世纪冒险史诗风" },
                          ]
                      ).map((st) => (
                        <option key={st.id} value={st.id}>
                          {st.name}
                        </option>
                      ))}
                      <option value="none">关闭内置文风（仅使用酒馆预设）</option>
                    </select>
                  </PixelBox>
                </div>
              )}

                  {currentSave?.era === "douluo_2" && (
                    <div className="sm:col-span-2 flex items-center justify-between p-2.5 bg-px-bg border border-px-accent/40">
                      <div>
                        <div className="font-bold text-px-accent">神界干预</div>
                        <details className="hint"><summary aria-label="说明">ⓘ</summary>定期评估下界偏离万年大计的程度，前期通过代理人试探纠偏，失控时可能撕破脸皮亲自下场</details>
                      </div>
                      <PixelButton
                        size="sm"
                        variant={currentSave.divine_watch_enabled !== false ? "primary" : "secondary"}
                        onClick={() => void setDivineWatchEnabled(!(currentSave.divine_watch_enabled !== false))}
                      >
                        {currentSave.divine_watch_enabled !== false ? "已启用" : "已关闭"}
                      </PixelButton>
                    </div>
                  )}
            </div>
          )}

          {tab==="general" && (
            <div className="reader-prefs">
              <PixelBox variant="subtle" className="p-3.5 space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <label className="flex items-center justify-between gap-2">
                    主题
                    <select className="pixel-input p-2" value={uiTheme} onChange={toggleUiTheme}>
                      <option value="bright">浅色羊皮纸</option>
                      <option value="dark">夜间手账</option>
                    </select>
                  </label>
                  <label className="flex items-center justify-between gap-2">
                    正文字体
                    <select className="pixel-input p-2" value={storyPixelFont ? "pixel" : "normal"} onChange={toggleStoryPixelFont}>
                      <option value="normal">阅读体</option>
                      <option value="pixel">像素体</option>
                    </select>
                  </label>

                  <div className="sm:col-span-2 p-3 bg-px-bg border-2 border-px-gold/60 space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="font-bold text-px-gold">界面缩放</div>
                        <details className="hint"><summary aria-label="说明">ⓘ</summary>等比缩放全部按钮、侧栏面板、创卡向导与弹窗文字（自动本地记忆，支持 85%–150%）</details>
                      </div>
                      <span className="px-2 py-0.5 border border-px-gold bg-px-panel-alt font-bold text-px-gold">
                        当前 {uiFontScale}%
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {UI_FONT_SCALE_PRESETS.map((opt) => {
                        const active = uiFontScale === opt.scale;
                        return (
                          <button
                            key={opt.scale}
                            type="button"
                            onClick={() => setUiFontScale(opt.scale)}
                            className={`px-2.5 py-1 border-2 font-bold transition-colors ${
                              active
                                ? "pixel-btn-primary border-px-border"
                                : "border-px-border bg-px-panel text-px-text hover:border-px-gold"
                            }`}
                          >
                            {opt.label}
                          </button>
                        );
                      })}
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="text-[11px] text-px-muted shrink-0">85%</span>
                      <input
                        type="range" aria-label="界面缩放"
                        min={85}
                        max={150}
                        step={5}
                        value={uiFontScale}
                        onChange={(e) => setUiFontScale(Number(e.target.value))}
                        className="flex-1 accent-px-gold cursor-pointer"
                      />
                      <span className="text-[11px] text-px-muted shrink-0">150%</span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between p-2.5 bg-px-bg border border-px-border">
                    <div className="font-bold text-px-text">正文字号</div>
                    <div className="flex gap-1">
                      {FONT_SIZE_OPTIONS.map((opt) => (
                        <button
                          key={opt.key}
                          type="button"
                          onClick={() => setStoryFontSize(opt.key)}
                          className={`px-2 py-1 border font-bold ${
                            storyFontSize === opt.key
                              ? "border-px-gold bg-px-gold text-px-border"
                              : "border-px-border bg-px-panel text-px-muted hover:text-px-text"
                          }`}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  {currentSave && (
                    <div className="flex items-center justify-between p-2.5 bg-px-bg border border-px-border">
                      <div>
                        <div className="font-bold text-px-text">回合弹幕</div>
                        <details className="hint"><summary aria-label="说明">ⓘ</summary>并行吐槽氛围，绝不回灌提示词</details>
                      </div>
                      <PixelButton
                        size="sm"
                        variant={currentSave.enable_danmaku ? "primary" : "secondary"}
                        onClick={() => void toggleDanmaku()}
                      >
                        {currentSave.enable_danmaku ? "已开启" : "已关闭"}
                      </PixelButton>
                    </div>
                  )}

                </div>
              </PixelBox>
              <section className="type-sample" aria-label="正文预览">
                <h3>阅读预览</h3>
                <p className={storyStyle(storyPixelFont,storyFontSize)}>薄雾散去，山谷里传来一声清脆的鸟鸣。你站在渡口，望见河对岸的小镇亮起了第一盏灯。</p>
              </section>
            </div>
          )}

          {/* ==================== TAB 2: API & FULL MODEL PARAMETERS (Item 4) ==================== */}
          {tab === "model" && (
            <div className="space-y-3">
              <ModelUsage />
              <div className="role-picker">
                {draft.map(p=><button key={p.role} aria-label={ROLE_META[p.role].label} aria-pressed={role===p.role}
                  onClick={()=>setRole(p.role)}>{ROLE_META[p.role].label.replace("模型","")}</button>)}
              </div>
              {draft.filter(p=>p.role===role).map((item) => {
                const meta = ROLE_META[item.role];
                const isDefault = item.role === "default";
                const active = isDefault || item.enabled;
                const ms = modelStates[item.role];
                const rawModels = ms?.models ?? [];
                const filterText = (ms?.filter ?? "").trim().toLowerCase();
                const filteredModels = filterText
                  ? rawModels.filter((m) => m.toLowerCase().includes(filterText))
                  : rawModels;
                const showManual = ms?.manualMode || rawModels.length === 0;
                const ep = item.extra_params ?? {};
                const paramsOpen = !!expandedParams[item.role];

                return (
                  <PixelBox key={item.role} variant="subtle" className="p-3 space-y-2.5">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="text-sm font-bold text-px-text">{meta.label}</div>
                        <details className="hint"><summary aria-label="说明">ⓘ</summary>{meta.desc}</details>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        {!isDefault && (
                          <label className="inline-flex items-center gap-1.5 text-xs text-px-gold cursor-pointer">
                            <input
                              type="checkbox"
                              checked={item.enabled}
                              onChange={(e) => updateField(item.role, { enabled: e.target.checked })}
                              className="accent-px-gold"
                            />
                            独立 API 端点
                          </label>
                        )}
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedParams((prev) => ({ ...prev, [item.role]: !prev[item.role] }))
                          }
                          className="px-2 py-0.5 border border-px-highlight text-[11px] text-px-gold hover:bg-px-panel-alt"
                        >
                          {paramsOpen ? "收起模型参数 ▴" : "展开模型参数 ▾"}
                        </button>
                      </div>
                    </div>

                    {active && (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        <label className="block sm:col-span-2">
                          <span className="text-[11px] text-px-muted">Base URL（兼容 OpenAI / 反代 / 本地 Ollama）</span>
                          <input
                            type="text"
                            value={item.base_url}
                            onChange={(e) => updateField(item.role, { base_url: e.target.value })}
                            placeholder="https://api.deepseek.com/v1"
                            className="pixel-input w-full mt-0.5 px-2.5 py-1.5 text-xs"
                          />
                        </label>
                        <label className="block">
                          <span className="text-[11px] text-px-muted">API Key</span>
                          <input
                            type="password"
                            value={item.api_key}
                            onChange={(e) => updateField(item.role, { api_key: e.target.value, clear_api_key: false })}
                            placeholder={item.has_api_key && !item.clear_api_key ? "已保存，留空保留原密钥" : "sk-..."}
                            className="pixel-input w-full mt-0.5 px-2.5 py-1.5 text-xs"
                          />
                        </label>
                        {item.has_api_key && !item.api_key && (
                          <label className="flex items-center gap-2 text-xs">
                            <input type="checkbox" checked={!!item.clear_api_key}
                              onChange={e => updateField(item.role, { clear_api_key: e.target.checked })} />
                            保存时清除此角色的密钥
                          </label>
                        )}
                        <div className="space-y-1">
                          <div className="flex items-center justify-between">
                            <span className="text-[11px] text-px-muted">模型名称</span>
                            <button
                              type="button"
                              disabled={ms?.loading || (!item.api_key.trim() && !item.base_url.trim() && (!item.has_api_key || item.clear_api_key))}
                              onClick={() => void fetchModelsForRole(item)}
                              className="text-[11px] text-px-gold hover:underline disabled:opacity-40"
                            >
                              {ms?.loading ? "读取中..." : "↻ 读取模型列表"}
                            </button>
                          </div>
                          {!showManual ? (
                            <select
                              value={item.model_name}
                              onChange={(e) => updateField(item.role, { model_name: e.target.value })}
                              className="pixel-input w-full px-2 py-1.5 text-xs"
                            >
                              {!item.model_name && <option value="">— 选择模型 —</option>}
                              {filteredModels.map((mid) => (
                                <option key={mid} value={mid}>
                                  {mid}
                                </option>
                              ))}
                            </select>
                          ) : (
                            <input
                              type="text"
                              value={item.model_name}
                              onChange={(e) => updateField(item.role, { model_name: e.target.value })}
                              placeholder="gpt-4o / deepseek-chat / claude-sonnet / gemini-2.5-pro"
                              className="pixel-input w-full px-2.5 py-1.5 text-xs"
                            />
                          )}
                          {ms?.error && <div className="text-[10px] text-px-gold">⚠ {ms.error}</div>}
                        </div>
                      </div>
                    )}

                    {/* Advanced Model Parameters Grid (Works for global default AND per-role overrides!) */}
                    {paramsOpen && (
                      <div className="p-2.5 bg-px-bg border border-px-border/80 space-y-2.5">
                        <div className="text-[11px] font-bold text-px-gold">
                          推理与生成参数（留空则继承{isDefault ? "模型默认" : "全局默认"}）
                        </div>
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                          <label className="block">
                            <span className="text-[10px] text-px-muted">温度 Temperature (0–2)</span>
                            <input
                              type="number"
                              step={0.05}
                              min={0}
                              max={2}
                              value={ep.temperature !== undefined ? String(ep.temperature) : ""}
                              onChange={(e) =>
                                updateExtra(
                                  item.role,
                                  "temperature",
                                  e.target.value === "" ? undefined : Number(e.target.value),
                                )
                              }
                              placeholder="如 0.85"
                              className="pixel-input w-full mt-0.5 px-2 py-1 text-xs"
                            />
                          </label>
                          <label className="block">
                            <span className="text-[10px] text-px-muted">Top-P (0–1)</span>
                            <input
                              type="number"
                              step={0.05}
                              min={0}
                              max={1}
                              value={ep.top_p !== undefined ? String(ep.top_p) : ""}
                              onChange={(e) =>
                                updateExtra(
                                  item.role,
                                  "top_p",
                                  e.target.value === "" ? undefined : Number(e.target.value),
                                )
                              }
                              placeholder="如 0.95"
                              className="pixel-input w-full mt-0.5 px-2 py-1 text-xs"
                            />
                          </label>
                          <label className="block">
                            <span className="text-[10px] text-px-muted">最大回复长度 max_tokens</span>
                            <input
                              type="number"
                              step={256}
                              min={256}
                              max={65536}
                              value={ep.max_tokens !== undefined ? String(ep.max_tokens) : ""}
                              onChange={(e) =>
                                updateExtra(
                                  item.role,
                                  "max_tokens",
                                  e.target.value === "" ? undefined : Number(e.target.value),
                                )
                              }
                              placeholder="如 4096"
                              className="pixel-input w-full mt-0.5 px-2 py-1 text-xs"
                            />
                          </label>
                          <label className="block">
                            <span className="text-[10px] text-px-muted">输出模式（流式/非流式）</span>
                            <select
                              value={ep.stream_enabled === false ? "false" : "true"}
                              onChange={(e) =>
                                updateExtra(item.role, "stream_enabled", e.target.value === "true")
                              }
                              className="pixel-input w-full mt-0.5 px-2 py-1 text-xs"
                            >
                              <option value="true">流式传输 (SSE 实时打字)</option>
                              <option value="false">非流式 (整段返回，防断流)</option>
                            </select>
                          </label>

                          <label className="block">
                            <span className="text-[10px] text-px-muted">原文最多携带轮数 (history_turns)</span>
                            <input
                              type="number"
                              min={2}
                              max={60}
                              value={ep.history_turns !== undefined ? String(ep.history_turns) : ""}
                              onChange={(e) =>
                                updateExtra(
                                  item.role,
                                  "history_turns",
                                  e.target.value === "" ? undefined : Number(e.target.value),
                                )
                              }
                              placeholder="默认 12 轮"
                              className="pixel-input w-full mt-0.5 px-2 py-1 text-xs"
                            />
                          </label>
                          <label className="block">
                            <span className="text-[10px] text-px-muted">世界书 Token 预算</span>
                            <input
                              type="number"
                              step={200}
                              min={400}
                              max={20000}
                              value={ep.worldbook_token_budget !== undefined ? String(ep.worldbook_token_budget) : ""}
                              onChange={(e) =>
                                updateExtra(
                                  item.role,
                                  "worldbook_token_budget",
                                  e.target.value === "" ? undefined : Number(e.target.value),
                                )
                              }
                              placeholder="默认 3800"
                              className="pixel-input w-full mt-0.5 px-2 py-1 text-xs"
                            />
                          </label>
                          {(item.role === "default" || item.role === "narrator") && (
                            <>
                              <label className="block">
                                <span className="text-[10px] text-px-muted">叙事上下文窗口（含输出 Token）</span>
                                <input type="number" min={4096} max={2000000}
                                  value={String(ep.context_window ?? "")}
                                  onChange={(e) => updateExtra(item.role, "context_window", e.target.value === "" ? undefined : Number(e.target.value))}
                                  placeholder="自动，通常 24576"
                                  className="pixel-input w-full mt-0.5 px-2 py-1 text-xs" />
                              </label>
                              <label className="block">
                                <span className="text-[10px] text-px-muted">记忆召回 Token 上限（0 关闭）</span>
                                <input type="number" min={0} max={20000}
                                  value={String(ep.memory_token_budget ?? "")}
                                  onChange={(e) => updateExtra(item.role, "memory_token_budget", e.target.value === "" ? undefined : Number(e.target.value))}
                                  placeholder="默认 2400"
                                  className="pixel-input w-full mt-0.5 px-2 py-1 text-xs" />
                              </label>
                              <p className="col-span-full text-[11px] text-px-muted">
                                按模型实际窗口填写。先预留输出和永久设定，再按剩余空间选取前情与完整对话。留空继承默认配置，Token 数为估算值。
                              </p>
                            </>
                          )}
                          <label className="block">
                            <span className="text-[10px] text-px-muted">推理思考强度 (reasoning_effort)</span>
                            <select
                              value={String(ep.reasoning_effort ?? "")}
                              onChange={(e) =>
                                updateExtra(item.role, "reasoning_effort", e.target.value || undefined)
                              }
                              className="pixel-input w-full mt-0.5 px-2 py-1 text-xs"
                            >
                              <option value="">不指定（默认）</option>
                              <option value="minimal">极低 (minimal)</option>
                              <option value="low">低 (low)</option>
                              <option value="medium">中 (medium)</option>
                              <option value="high">高 (high)</option>
                            </select>
                          </label>
                          <label className="block">
                            <span className="text-[10px] text-px-muted">思考预算 Token (thinking_budget)</span>
                            <div className="flex items-center gap-1 mt-0.5">
                              <input
                                type="checkbox"
                                checked={Boolean(ep.thinking_enabled)}
                                onChange={(e) => updateExtra(item.role, "thinking_enabled", e.target.checked)}
                                title="启用显式 thinking.budget_tokens"
                                className="accent-px-gold"
                              />
                              <input
                                type="number"
                                step={512}
                                min={0}
                                max={32768}
                                disabled={!ep.thinking_enabled}
                                value={ep.thinking_budget !== undefined ? String(ep.thinking_budget) : ""}
                                onChange={(e) =>
                                  updateExtra(
                                    item.role,
                                    "thinking_budget",
                                    e.target.value === "" ? undefined : Number(e.target.value),
                                  )
                                }
                                placeholder="如 2048"
                                className="pixel-input flex-1 px-1.5 py-1 text-xs disabled:opacity-40"
                              />
                            </div>
                          </label>

                          <label className="block">
                            <span className="text-[10px] text-px-muted">存在惩罚 Presence (-2~2)</span>
                            <input
                              type="number"
                              step={0.1}
                              min={-2}
                              max={2}
                              value={ep.presence_penalty !== undefined ? String(ep.presence_penalty) : ""}
                              onChange={(e) =>
                                updateExtra(
                                  item.role,
                                  "presence_penalty",
                                  e.target.value === "" ? undefined : Number(e.target.value),
                                )
                              }
                              placeholder="如 0.2"
                              className="pixel-input w-full mt-0.5 px-2 py-1 text-xs"
                            />
                          </label>
                          <label className="block">
                            <span className="text-[10px] text-px-muted">频率惩罚 Frequency (-2~2)</span>
                            <input
                              type="number"
                              step={0.1}
                              min={-2}
                              max={2}
                              value={ep.frequency_penalty !== undefined ? String(ep.frequency_penalty) : ""}
                              onChange={(e) =>
                                updateExtra(
                                  item.role,
                                  "frequency_penalty",
                                  e.target.value === "" ? undefined : Number(e.target.value),
                                )
                              }
                              placeholder="如 0.1"
                              className="pixel-input w-full mt-0.5 px-2 py-1 text-xs"
                            />
                          </label>
                          <label className="block sm:col-span-2">
                            <span className="text-[10px] text-px-muted">自定义额外 JSON (extra_body，可选)</span>
                            <input
                              type="text"
                              value={
                                typeof ep.custom_extra_body === "string"
                                  ? ep.custom_extra_body
                                  : ep.custom_extra_body
                                    ? JSON.stringify(ep.custom_extra_body)
                                    : ""
                              }
                              onChange={(e) => updateExtra(item.role, "custom_extra_body", e.target.value || undefined)}
                              placeholder='例如：{"top_k": 40}'
                              className="pixel-input w-full mt-0.5 px-2 py-1 text-xs font-mono"
                            />
                          </label>
                        </div>
                      </div>
                    )}
                  </PixelBox>
                );
              })}

              <p className="text-xs text-px-muted">初次使用只需填写默认模型。测试会发送两条短请求，可能产生费用，不发送剧情。</p>
              <div className="pref-save flex flex-wrap gap-2 justify-end">
                <PixelButton variant="secondary" disabled={saving} onClick={() => void handleSaveModels(true)}>
                  保存并测试生成
                </PixelButton>
                <PixelButton variant="primary" disabled={saving} onClick={() => void handleSaveModels()}>
                  {saving ? "保存中..." : "保存模型设置"}
                </PixelButton>
              </div>
            </div>
          )}

          {/* ==================== TAB 3: ADVANCED TOOLS ==================== */}
          {tab === "tools" && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <PixelBox variant="subtle" className="p-4 space-y-2.5">
                <div className="text-sm font-bold text-px-gold">酒馆预设</div>
                
                <PixelButton
                  variant="primary"
                  onClick={() => {
                    onClose();
                    onOpenPresets();
                  }}
                >
                  管理预设
                </PixelButton>
              </PixelBox>

              <PixelBox variant="subtle" className="p-4 space-y-2.5">
                <div className="text-sm font-bold text-px-gold">提示词预览 · 含剧透</div>
                
                <PixelButton
                  variant="primary"
                  onClick={() => {
                    onClose();
                    onOpenPromptPreview();
                  }}
                >
                  查看提示词
                </PixelButton>
              </PixelBox>
            </div>
          )}
        </div>
      </PixelBox>
    </div>
  );
}

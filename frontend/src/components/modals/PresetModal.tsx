import { useEffect, useState } from "react";
import {
  api,
  type PresetItem,
  type PresetPromptItem,
  type PresetSamplingParams,
} from "../../api/client";
import { useGameStore } from "../../store/gameStore";
import { PixelBox } from "../pixel/PixelBox";
import { PixelButton } from "../pixel/PixelButton";

interface PresetModalProps {
  open: boolean;
  onClose: () => void;
}

const EMPTY_SAMPLING: PresetSamplingParams = {
  temperature: 0.8,
  top_p: 0.95,
  max_tokens: 2048,
  presence_penalty: null,
  frequency_penalty: null,
};

export function PresetModal({ open, onClose }: PresetModalProps) {
  const { saves, currentSaveId, writingStyles, setWritingStyle } = useGameStore();
  const currentSave = saves.find((s) => s.id === currentSaveId);
  const [presets, setPresets] = useState<PresetItem[]>([]);
  const [tab, setTab] = useState<"list" | "import" | "edit">("list");
  const [customStyleText, setCustomStyleText] = useState("");
  const [styleSavedMsg, setStyleSavedMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Draft state for importing or editing a preset
  const [editingId, setEditingId] = useState<number | null>(null);
  const [draftName, setDraftName] = useState("");
  const [draftSampling, setDraftSampling] = useState<PresetSamplingParams>(EMPTY_SAMPLING);
  const [draftPrompts, setDraftPrompts] = useState<PresetPromptItem[]>([]);
  const [activateOnSave, setActivateOnSave] = useState(true);
  const [rawJsonText, setRawJsonText] = useState("");
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null);

  const loadPresets = async () => {
    setLoading(true);
    try {
      const list = await api.listPresets();
      setPresets(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "加载预设列表失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open) {
      setTab("list");
      setNotice(null);
      setError(null);
      setStyleSavedMsg(null);
      setCustomStyleText(currentSave?.writing_style_custom ?? "");
      void loadPresets();
    }
  }, [open, currentSave?.writing_style_custom]);

  if (!open) return null;

  const parseRawPresetText = async (text: string, filename = "") => {
    setError(null);
    setNotice(null);
    try {
      const parsedObj = JSON.parse(text) as Record<string, unknown>;
      const res = await api.parseStPreset(parsedObj, filename);
      setEditingId(null);
      setDraftName(res.suggested_name);
      setDraftSampling(res.sampling_params);
      setDraftPrompts(res.prompts);
      setActivateOnSave(true);
      setTab("edit");
      setNotice(
        `已解析 ${res.total_count} 条预设条目：推荐保留 ${res.recommended_enabled_count} 条，自动取消勾选高风险/占位符 ${res.flagged_count} 条。请复核勾选后保存。`,
      );
    } catch (err) {
      setError(err instanceof Error ? `解析酒馆 Preset JSON 失败：${err.message}` : "JSON 格式有误");
    }
  };

  const handleFileChange = async (file: File | null) => {
    if (!file) return;
    const text = await file.text();
    setRawJsonText(text);
    await parseRawPresetText(text, file.name);
  };

  const startEditPreset = (item: PresetItem) => {
    setEditingId(item.id);
    setDraftName(item.name);
    setDraftSampling({ ...item.sampling_params });
    setDraftPrompts(item.prompts.map((p) => ({ ...p })));
    setActivateOnSave(item.is_active);
    setExpandedIdx(null);
    setError(null);
    setNotice(null);
    setTab("edit");
  };

  const startBlankPreset = () => {
    setEditingId(null);
    setDraftName("自定义斗罗文风预设");
    setDraftSampling({ ...EMPTY_SAMPLING });
    setDraftPrompts([
      {
        identifier: "style_main",
        name: "史诗玄幻文风指引",
        role: "system",
        content:
          "请以细腻、具有武侠与玄幻画面感的笔触描写{{user}}的冒险，注重魂技光效、魂压细节与人物微表情，避免机械复述设定。",
        enabled: true,
        injection_order: 0,
        marker: false,
        flagged: false,
        flag_reasons: [],
      },
    ]);
    setActivateOnSave(true);
    setTab("edit");
  };

  const togglePromptEnabled = (idx: number) => {
    setDraftPrompts((prev) =>
      prev.map((p, i) => (i === idx ? { ...p, enabled: !p.enabled } : p)),
    );
  };

  const movePrompt = (idx: number, delta: -1 | 1) => {
    const target = idx + delta;
    if (target < 0 || target >= draftPrompts.length) return;
    setDraftPrompts((prev) => {
      const next = [...prev];
      const [moved] = next.splice(idx, 1);
      next.splice(target, 0, moved);
      return next.map((p, i) => ({ ...p, injection_order: i }));
    });
  };

  const updatePromptContent = (idx: number, content: string) => {
    setDraftPrompts((prev) => prev.map((p, i) => (i === idx ? { ...p, content } : p)));
  };

  const addCustomPromptItem = () => {
    setDraftPrompts((prev) => [
      ...prev,
      {
        identifier: `custom_${Date.now()}`,
        name: "新增文风条目",
        role: "system",
        content: "",
        enabled: true,
        injection_order: prev.length,
        marker: false,
        flagged: false,
        flag_reasons: [],
      },
    ]);
    setExpandedIdx(draftPrompts.length);
  };

  const removePromptItem = (idx: number) => {
    setDraftPrompts((prev) =>
      prev.filter((_, i) => i !== idx).map((p, i) => ({ ...p, injection_order: i })),
    );
  };

  const handleSavePreset = async () => {
    if (!draftName.trim()) {
      setError("请输入预设名称");
      return;
    }
    setLoading(true);
    setError(null);
    try {
      let saved: PresetItem;
      if (editingId !== null) {
        saved = await api.updatePreset(editingId, {
          name: draftName.trim(),
          sampling_params: draftSampling,
          prompts: draftPrompts,
          is_active: activateOnSave,
        });
      } else {
        saved = await api.createPreset(
          {
            name: draftName.trim(),
            sampling_params: draftSampling,
            prompts: draftPrompts,
            is_active: activateOnSave,
          },
        );
      }
      if (activateOnSave) {
        await api.activatePreset(saved.id, currentSaveId);
      }
      await loadPresets();
      setNotice(`已保存预设「${saved.name}」${activateOnSave ? "并设为当前生效" : ""}。`);
      setTab("list");
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存预设失败");
    } finally {
      setLoading(false);
    }
  };

  const handleActivate = async (presetId: number) => {
    setLoading(true);
    try {
      await api.activatePreset(presetId, currentSaveId);
      await loadPresets();
      setNotice("已切换当前生效的酒馆预设。");
    } catch (err) {
      setError(err instanceof Error ? err.message : "切换失败");
    } finally {
      setLoading(false);
    }
  };

  const handleDeactivateAll = async () => {
    setLoading(true);
    try {
      await api.deactivateAllPresets(currentSaveId);
      await loadPresets();
      setNotice("已关闭所有酒馆预设，恢复默认叙事文风。");
    } catch (err) {
      setError(err instanceof Error ? err.message : "操作失败");
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (presetId: number) => {
    setLoading(true);
    try {
      await api.deletePreset(presetId);
      await loadPresets();
      setNotice("已删除预设。");
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除失败");
    } finally {
      setLoading(false);
    }
  };

  const numInput = (val: number | null | undefined) => (val == null ? "" : String(val));
  const parseNum = (s: string) => {
    const trimmed = s.trim();
    if (!trimmed) return null;
    const n = Number(trimmed);
    return Number.isFinite(n) ? n : null;
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <PixelBox variant="gold" className="w-full max-w-4xl max-h-[88vh] flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between border-b-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <div>
            <h2 className="text-base font-bold text-px-gold tracking-wide">
              酒馆预设
            </h2>
            <p className="text-xs text-px-muted mt-0.5">
              自动标记 jailbreak / NSFW / 前端状态栏 / &lt;script&gt; / regex / 空 marker 建议取消勾选，保留纯净文风注入 L2
            </p>
          </div>
          <PixelButton size="sm" variant="ghost" onClick={onClose}>
            ✕
          </PixelButton>
        </div>

        {/* Tab Bar */}
        <div className="flex items-center justify-between gap-2 px-4 py-2 border-b-2 border-px-border bg-px-bg">
          <div className="flex items-center gap-2">
            <PixelButton
              size="sm"
              variant={tab === "list" ? "primary" : "secondary"}
              onClick={() => setTab("list")}
            >
              已保存预设 ({presets.length})
            </PixelButton>
            <PixelButton
              size="sm"
              variant={tab === "import" ? "primary" : "secondary"}
              onClick={() => {
                setError(null);
                setNotice(null);
                setTab("import");
              }}
            >
              导入酒馆 JSON
            </PixelButton>
            <PixelButton size="sm" variant="ghost" onClick={startBlankPreset}>
              + 新建空白预设
            </PixelButton>
          </div>
          {presets.some((p) => p.is_active) && tab === "list" && (
            <PixelButton size="sm" variant="ghost" onClick={handleDeactivateAll} disabled={loading}>
              恢复默认文风
            </PixelButton>
          )}
        </div>

        {/* Alerts */}
        {(error || notice) && (
          <div className="px-4 pt-2.5">
            {error && (
              <div className="px-3 py-2 text-xs bg-px-danger/10 border border-px-danger/40 text-px-danger">
                {error}
              </div>
            )}
            {notice && (
              <div className="px-3 py-2 text-xs bg-px-ok/10 border border-px-ok/40 text-px-ok">
                {notice}
              </div>
            )}
          </div>
        )}

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {tab === "list" && (
            <>
              {/* V0.0.3 Built-in Default Writing Style Presets (Layered with ST Presets) */}
              {currentSave && (
                <PixelBox variant="parchment" className="p-3.5 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <div className="text-sm font-bold text-px-gold">
                        ✦ 内置默认文风预设（与下方酒馆 ST 预设分层兼容）
                      </div>
                      <div className="text-xs text-px-muted">
                        选择喜欢的叙事文风注入 L2；若想纯用下方酒馆 ST 预设，可切换为「仅酒馆预设」
                      </div>
                    </div>
                    {styleSavedMsg && (
                      <span className="text-xs font-bold text-px-ok">{styleSavedMsg}</span>
                    )}
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                    {writingStyles.map((st) => {
                      const active = (currentSave.writing_style || "douluo_canon") === st.id;
                      return (
                        <button
                          key={st.id}
                          type="button"
                          onClick={async () => {
                            await setWritingStyle(st.id, customStyleText);
                            setStyleSavedMsg(`已切换为「${st.name}」`);
                          }}
                          className={`text-left p-2.5 border-2 transition-colors ${
                            active
                              ? "border-px-gold bg-px-panel shadow-sm"
                              : "border-px-border/60 bg-px-panel/60 hover:border-px-gold"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-1">
                            <span className="font-bold text-xs text-px-text">{st.name}</span>
                            {active && (
                              <span className="px-1.5 py-0.5 text-[10px] pixel-btn-primary">生效中</span>
                            )}
                          </div>
                          <div className="text-[11px] text-px-muted mt-1 leading-snug">
                            {st.tagline}
                          </div>
                        </button>
                      );
                    })}
                    <button
                      type="button"
                      onClick={async () => {
                        await setWritingStyle("none", customStyleText);
                        setStyleSavedMsg("已关闭内置文风（仅使用酒馆 ST 预设）");
                      }}
                      className={`text-left p-2.5 border-2 transition-colors ${
                        currentSave.writing_style === "none"
                          ? "border-px-gold bg-px-panel"
                          : "border-px-border/60 bg-px-panel/60 hover:border-px-gold"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-1">
                        <span className="font-bold text-xs text-px-text">关闭内置文风</span>
                        {currentSave.writing_style === "none" && (
                          <span className="px-1.5 py-0.5 text-[10px] pixel-btn-primary">生效中</span>
                        )}
                      </div>
                      <div className="text-[11px] text-px-muted mt-1 leading-snug">
                        完全交给下方导入的酒馆 ST 预设或模型原生风格
                      </div>
                    </button>
                  </div>

                  {/* Active Style Prompt Preview + Optional Custom Override */}
                  {(() => {
                    const activeObj = writingStyles.find((s) => s.id === (currentSave.writing_style || "douluo_canon"));
                    return activeObj ? (
                      <div className="bg-px-bg/75 border border-px-border p-2.5 text-xs text-px-text whitespace-pre-wrap leading-relaxed">
                        {activeObj.prompt_text}
                      </div>
                    ) : null;
                  })()}

                  <div className="flex items-end gap-2">
                    <label className="flex-1 block">
                      <span className="text-xs font-bold text-px-muted">补充个人文风要求（可选，会叠加到当前文风之后）</span>
                      <textarea
                        rows={2}
                        value={customStyleText}
                        onChange={(e) => setCustomStyleText(e.target.value)}
                        placeholder="例如：多写环境光影与人物微表情，每次对话控制在 600 字左右..."
                        className="pixel-input w-full mt-1 p-2 text-xs"
                      />
                    </label>
                    <PixelButton
                      size="sm"
                      variant="primary"
                      onClick={async () => {
                        await setWritingStyle(currentSave.writing_style || "douluo_canon", customStyleText);
                        setStyleSavedMsg("已保存补充文风要求");
                      }}
                    >
                      保存微调
                    </PixelButton>
                  </div>
                </PixelBox>
              )}

              <div className="text-xs font-bold text-px-gold pt-1">酒馆 SillyTavern JSON 预设列表</div>

              {presets.length === 0 ? (
                <PixelBox variant="subtle" className="p-6 text-center space-y-3">
                  <p className="text-sm text-px-muted">尚未导入任何 SillyTavern Preset 预设。</p>
                  <div className="flex justify-center gap-2">
                    <PixelButton variant="primary" onClick={() => setTab("import")}>
                      导入酒馆 Preset JSON
                    </PixelButton>
                    <PixelButton variant="secondary" onClick={startBlankPreset}>
                      新建自定义文风预设
                    </PixelButton>
                  </div>
                </PixelBox>
              ) : (
                <div className="space-y-2.5">
                  {presets.map((p) => {
                    const enabledCount = p.prompts.filter((x) => x.enabled && !x.marker).length;
                    return (
                      <PixelBox
                        key={p.id}
                        variant={p.is_active ? "gold" : "subtle"}
                        className="p-3 flex flex-wrap items-center justify-between gap-3"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="font-bold text-sm text-px-text">{p.name}</span>
                            {p.is_active && (
                              <span className="px-1.5 py-0.5 text-[10px] bg-px-gold text-px-border font-bold">
                                当前生效
                              </span>
                            )}
                          </div>
                          <div className="text-xs text-px-muted mt-1 flex flex-wrap gap-3">
                            <span>启用条目：{enabledCount}/{p.prompts.length}</span>
                            {p.sampling_params.temperature != null && (
                              <span>Temp: {p.sampling_params.temperature}</span>
                            )}
                            {p.sampling_params.top_p != null && (
                              <span>Top-P: {p.sampling_params.top_p}</span>
                            )}
                            {p.sampling_params.max_tokens != null && (
                              <span>MaxTok: {p.sampling_params.max_tokens}</span>
                            )}
                          </div>
                        </div>
                        <div className="flex items-center gap-2">
                          {!p.is_active && (
                            <PixelButton size="sm" variant="primary" onClick={() => handleActivate(p.id)}>
                              设为生效
                            </PixelButton>
                          )}
                          <PixelButton size="sm" variant="secondary" onClick={() => startEditPreset(p)}>
                            编辑/筛选
                          </PixelButton>
                          <PixelButton size="sm" variant="danger" onClick={() => handleDelete(p.id)}>
                            删除
                          </PixelButton>
                        </div>
                      </PixelBox>
                    );
                  })}
                </div>
              )}
            </>
          )}

          {tab === "import" && (
            <div className="space-y-3">
              <PixelBox variant="subtle" className="p-4 space-y-3">
                <div className="text-sm font-bold text-px-gold">
                  方式 1：上传 SillyTavern 导出的 Chat Completion Preset (.json)
                </div>
                <input
                  type="file"
                  accept=".json,application/json"
                  onChange={(e) => void handleFileChange(e.target.files?.[0] ?? null)}
                  className="block w-full text-xs text-px-text file:mr-3 file:py-1.5 file:px-3 file:border-2 file:border-px-border file:bg-px-panel-alt file:text-px-gold hover:file:bg-px-gold hover:file:text-px-border cursor-pointer"
                />
              </PixelBox>

              <PixelBox variant="subtle" className="p-4 space-y-2.5">
                <div className="text-sm font-bold text-px-gold">
                  方式 2：直接粘贴 Preset JSON 原文
                </div>
                <textarea
                  rows={10}
                  value={rawJsonText}
                  onChange={(e) => setRawJsonText(e.target.value)}
                  placeholder='粘贴包含 "prompts" / "prompt_order" / "temperature" 的酒馆预设 JSON...'
                  className="pixel-input w-full p-2.5 text-xs font-mono"
                />
                <div className="flex justify-end">
                  <PixelButton
                    variant="primary"
                    disabled={!rawJsonText.trim()}
                    onClick={() => void parseRawPresetText(rawJsonText)}
                  >
                    解析并进入可视化筛选 →
                  </PixelButton>
                </div>
              </PixelBox>
            </div>
          )}

          {tab === "edit" && (
            <div className="space-y-3">
              {/* Preset Name + Sampling Params */}
              <PixelBox variant="subtle" className="p-3 space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <label className="block">
                    <span className="text-xs text-px-muted">预设名称</span>
                    <input
                      type="text"
                      value={draftName}
                      onChange={(e) => setDraftName(e.target.value)}
                      className="pixel-input w-full mt-1 px-2.5 py-1.5 text-sm"
                    />
                  </label>
                  <div className="flex items-end pb-1">
                    <label className="inline-flex items-center gap-2 text-xs text-px-gold cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={activateOnSave}
                        onChange={(e) => setActivateOnSave(e.target.checked)}
                        className="accent-px-gold"
                      />
                      保存后立即激活（注入 L2 并应用采样参数）
                    </label>
                  </div>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 pt-1 border-t border-px-border/60">
                  <label className="block">
                    <span className="text-[11px] text-px-muted">Temperature</span>
                    <input
                      type="number"
                      step="0.05"
                      value={numInput(draftSampling.temperature)}
                      onChange={(e) =>
                        setDraftSampling((s) => ({ ...s, temperature: parseNum(e.target.value) }))
                      }
                      className="pixel-input w-full mt-1 px-2 py-1 text-xs"
                    />
                  </label>
                  <label className="block">
                    <span className="text-[11px] text-px-muted">Top-P</span>
                    <input
                      type="number"
                      step="0.01"
                      value={numInput(draftSampling.top_p)}
                      onChange={(e) =>
                        setDraftSampling((s) => ({ ...s, top_p: parseNum(e.target.value) }))
                      }
                      className="pixel-input w-full mt-1 px-2 py-1 text-xs"
                    />
                  </label>
                  <label className="block">
                    <span className="text-[11px] text-px-muted">Max Tokens</span>
                    <input
                      type="number"
                      step="128"
                      value={numInput(draftSampling.max_tokens)}
                      onChange={(e) =>
                        setDraftSampling((s) => ({ ...s, max_tokens: parseNum(e.target.value) }))
                      }
                      className="pixel-input w-full mt-1 px-2 py-1 text-xs"
                    />
                  </label>
                  <label className="block">
                    <span className="text-[11px] text-px-muted">Presence Pen.</span>
                    <input
                      type="number"
                      step="0.1"
                      value={numInput(draftSampling.presence_penalty)}
                      onChange={(e) =>
                        setDraftSampling((s) => ({
                          ...s,
                          presence_penalty: parseNum(e.target.value),
                        }))
                      }
                      className="pixel-input w-full mt-1 px-2 py-1 text-xs"
                    />
                  </label>
                  <label className="block">
                    <span className="text-[11px] text-px-muted">Frequency Pen.</span>
                    <input
                      type="number"
                      step="0.1"
                      value={numInput(draftSampling.frequency_penalty)}
                      onChange={(e) =>
                        setDraftSampling((s) => ({
                          ...s,
                          frequency_penalty: parseNum(e.target.value),
                        }))
                      }
                      className="pixel-input w-full mt-1 px-2 py-1 text-xs"
                    />
                  </label>
                </div>
              </PixelBox>

              {/* Prompts List */}
              <div className="flex items-center justify-between">
                <div className="text-xs text-px-muted">
                  共 {draftPrompts.length} 条 · 已勾选{" "}
                  <span className="text-px-gold font-bold">
                    {draftPrompts.filter((p) => p.enabled).length}
                  </span>{" "}
                  条（自动替换 <code>{"{{user}}"}</code> 为主角名）
                </div>
                <PixelButton size="sm" variant="secondary" onClick={addCustomPromptItem}>
                  + 添加条目
                </PixelButton>
              </div>

              <div className="space-y-2">
                {draftPrompts.map((item, idx) => {
                  const isOpen = expandedIdx === idx;
                  return (
                    <PixelBox
                      key={`${item.identifier}_${idx}`}
                      variant={item.flagged ? "subtle" : "default"}
                      className={`p-2.5 space-y-1.5 ${item.flagged ? "opacity-85 border-px-gold/40" : ""}`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <input
                            type="checkbox"
                            checked={item.enabled}
                            onChange={() => togglePromptEnabled(idx)}
                            className="accent-px-gold shrink-0"
                          />
                          <span className="text-[10px] px-1.5 py-0.5 bg-px-bg text-px-muted uppercase shrink-0">
                            {item.role}
                          </span>
                          <span className="text-sm font-bold text-px-text truncate">
                            {item.name || item.identifier}
                          </span>
                          {item.flagged && (
                            <span className="text-[10px] px-1.5 py-0.5 bg-px-gold/10 text-px-gold shrink-0">
                              建议取消
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-1 shrink-0">
                          <PixelButton
                            size="sm"
                            variant="ghost"
                            disabled={idx === 0}
                            onClick={() => movePrompt(idx, -1)}
                          >
                            ↑
                          </PixelButton>
                          <PixelButton
                            size="sm"
                            variant="ghost"
                            disabled={idx === draftPrompts.length - 1}
                            onClick={() => movePrompt(idx, 1)}
                          >
                            ↓
                          </PixelButton>
                          <PixelButton
                            size="sm"
                            variant="ghost"
                            onClick={() => setExpandedIdx(isOpen ? null : idx)}
                          >
                            {isOpen ? "收起" : "详情"}
                          </PixelButton>
                          <PixelButton
                            size="sm"
                            variant="danger"
                            onClick={() => removePromptItem(idx)}
                          >
                            删
                          </PixelButton>
                        </div>
                      </div>

                      {item.flag_reasons.length > 0 && (
                        <div className="text-[11px] text-px-gold pl-5">
                          ⚠ {item.flag_reasons.join("；")}
                        </div>
                      )}

                      {!isOpen && item.content && (
                        <div className="text-xs text-px-muted pl-5 truncate">
                          {item.content.slice(0, 140)}
                        </div>
                      )}

                      {isOpen && (
                        <div className="pt-1.5 pl-5 space-y-2">
                          <textarea
                            rows={5}
                            value={item.content}
                            onChange={(e) => updatePromptContent(idx, e.target.value)}
                            className="pixel-input w-full p-2 text-xs font-mono"
                          />
                        </div>
                      )}
                    </PixelBox>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between border-t-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <span className="text-xs text-px-muted">
            {tab === "edit" ? "调整勾选与顺序后保存，即可在提示词预览 L2 查验效果" : "预设会自动持久化到本地 SQLite"}
          </span>
          <div className="flex gap-2">
            {tab === "edit" && (
              <>
                <PixelButton variant="secondary" onClick={() => setTab("list")}>
                  返回列表
                </PixelButton>
                <PixelButton variant="primary" disabled={loading} onClick={handleSavePreset}>
                  {loading ? "保存中..." : "保存预设"}
                </PixelButton>
              </>
            )}
            {tab !== "edit" && (
              <PixelButton variant="secondary" onClick={onClose}>
                关闭
              </PixelButton>
            )}
          </div>
        </div>
      </PixelBox>
    </div>
  );
}

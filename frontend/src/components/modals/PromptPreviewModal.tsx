import { useEffect, useState } from "react";
import { api, type PromptPreviewResponse } from "../../api/client";
import { useGameStore } from "../../store/gameStore";
import { PixelBox } from "../pixel/PixelBox";
import { PixelButton } from "../pixel/PixelButton";

interface PromptPreviewModalProps {
  open: boolean;
  onClose: () => void;
}

const LAYER_COLORS: Record<string, string> = {
  L1: "bg-px-danger/10 text-px-danger",
  L2: "bg-px-accent/10 text-px-accent",
  L3: "bg-px-gold/10 text-px-gold",
  L4: "bg-px-accent/10 text-px-accent",
  L5: "bg-px-ok/10 text-px-ok",
  L6: "bg-px-danger/10 text-px-danger",
};

export function PromptPreviewModal({ open, onClose }: PromptPreviewModalProps) {
  const { currentSaveId } = useGameStore();
  const [testInput, setTestInput] = useState("我准备动身前往星斗大森林外围猎取魂环");
  const [wbBudget, setWbBudget] = useState("");
  const [viewMode, setViewMode] = useState<"layers" | "raw">("layers");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [preview, setPreview] = useState<PromptPreviewResponse | null>(null);
  const [collapsedLayers, setCollapsedLayers] = useState<Record<string, boolean>>({});

  const fetchPreview = async (inputOverride?: string) => {
    if (!currentSaveId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await api.getPromptPreview(
        currentSaveId,
        inputOverride !== undefined ? inputOverride : testInput,
        wbBudget ? Number(wbBudget) : undefined,
      );
      setPreview(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "加载提示词预览失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open && currentSaveId) {
      void fetchPreview();
    }
  }, [open, currentSaveId]);

  if (!open) return null;

  const toggleLayer = (layer: string) => {
    setCollapsedLayers((prev) => ({ ...prev, [layer]: !prev[layer] }));
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <PixelBox variant="gold" className="w-full max-w-5xl max-h-[90vh] flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between border-b-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <div>
            <h2 className="text-base font-bold text-px-gold tracking-wide">
              提示词预览 · 含剧透
            </h2>
          </div>
          <PixelButton size="sm" variant="ghost" onClick={onClose}>
            ✕
          </PixelButton>
        </div>

        {/* Simulation Toolbar */}
        <div className="p-3 border-b-2 border-px-border bg-px-bg space-y-2.5">
          {!currentSaveId ? (
            <div className="text-xs text-px-gold">请先创建或选择一个存档后再预览提示词。</div>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="text"
                  value={testInput}
                  onChange={(e) => setTestInput(e.target.value)}
                  placeholder="输入测试行动（例如：前往星斗大森林打听唐三或冰火两仪眼的消息）..."
                  className="pixel-input flex-1 min-w-[240px] px-2.5 py-1.5 text-xs"
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void fetchPreview();
                  }}
                />
                <label className="flex items-center gap-1.5 text-xs text-px-muted shrink-0">
                  世界书预算
                  <input
                    type="number"
                    min={400}
                    max={20000}
                    placeholder="跟随设置"
                    step={200}
                    value={wbBudget}
                    onChange={(e) => setWbBudget(e.target.value)}
                    className="pixel-input w-24 px-2 py-1 text-xs"
                  />
                </label>
                <PixelButton
                  size="sm"
                  variant="primary"
                  disabled={loading}
                  onClick={() => void fetchPreview()}
                >
                  {loading ? "组装中..." : "刷新预览"}
                </PixelButton>
              </div>

              {preview && (
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="px-2 py-0.5 bg-px-gold text-px-border font-bold">
                      总计 ≈ {preview.total_estimated_tokens} Tokens
                    </span>
                    <span className="px-2 py-0.5 bg-px-panel border border-px-border text-px-text">
                      生效预设：{preview.active_preset_name ?? "默认文风"}
                    </span>
                    <span className="px-2 py-0.5 bg-px-panel border border-px-border text-px-gold">
                      命中世界书：{preview.triggered_worldbook.length} 条
                    </span>
                    <span className="px-2 py-0.5 bg-px-panel border border-px-border text-px-ok">
                      常驻事实 {preview.hem_count} · 已归档 {preview.ltm_count} · 本段 {preview.stm_count}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <PixelButton
                      size="sm"
                      variant={viewMode === "layers" ? "primary" : "secondary"}
                      onClick={() => setViewMode("layers")}
                    >
                      L1–L6 分层视图
                    </PixelButton>
                    <PixelButton
                      size="sm"
                      variant={viewMode === "raw" ? "primary" : "secondary"}
                      onClick={() => setViewMode("raw")}
                    >
                      原始 messages[] JSON
                    </PixelButton>
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {error && (
            <div className="px-3 py-2 text-xs bg-px-danger/10 border border-px-danger/40 text-px-danger">
              {error}
            </div>
          )}

          {preview && viewMode === "layers" && (
            <>
              <PixelBox variant="subtle" className="p-3 text-xs space-y-2">
                <div className="flex flex-wrap justify-between gap-2 text-px-text">
                  <strong className="text-px-gold">上下文窗口 {preview.context_window.toLocaleString()} Token</strong>
                  <span>预计输入 {preview.total_estimated_tokens.toLocaleString()} / {preview.input_budget.toLocaleString()} · 预留输出 {preview.reserved_output.toLocaleString()}</span>
                </div>
                <div className="flex h-2 bg-px-bg overflow-hidden">
                  <div className="bg-px-ok" style={{ width: (100 * preview.total_estimated_tokens / preview.context_window) + "%" }} />
                  <div className="bg-px-gold ml-auto" style={{ width: (100 * preview.reserved_output / preview.context_window) + "%" }} />
                </div>
                {preview.budget_error && <div role="alert" className="text-px-danger">{preview.budget_error}</div>}
                <div className="text-px-muted">
                  保留 {preview.history_turns_included} 回合原文 · 世界事实 {preview.hem_count} 条常驻 · 本轮略过 {preview.omitted_npcs} 名已知 NPC
                </div>
                <details>
                  <summary className="cursor-pointer text-px-gold font-bold">
                    本轮召回 {preview.recalled.length} 条往事 · 可用 {preview.memory_budget} Token
                  </summary>
                  <p className="text-px-muted py-1">按行动、场景、任务和时间检索。未选中的内容仍保留在存档内。此处为 GM 视角，可能包含剧透。</p>
                  {preview.recalled.map((m) => (
                    <div key={m.memory_id} className="pt-2 border-t border-px-border space-y-1">
                      <div className="text-px-gold">{m.reasons.join(" · ")} · 约 {m.estimated_tokens} Token</div>
                      <div className="text-px-text break-words leading-relaxed">{m.text}</div>
                    </div>
                  ))}
                </details>
              </PixelBox>
              {/* Triggered Worldbook Chips */}
              {preview.triggered_worldbook.length > 0 && (
                <PixelBox variant="subtle" className="p-3 space-y-1.5">
                  <div className="text-xs font-bold text-px-gold">
                    本轮 L3 世界书命中清单（按优先级与 Token 预算截断）
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {preview.triggered_worldbook.map((wb) => (
                      <span
                        key={wb.id}
                        className="px-2 py-0.5 text-[11px] bg-px-bg border border-px-border text-px-text"
                        title={`命中词：${wb.matched_keywords.join("、")} | 约 ${wb.estimated_tokens} tok`}
                      >
                        <span className="text-px-gold mr-1">[{wb.layer}]</span>
                        {wb.title}
                        <span className="text-px-muted ml-1">
                          ({wb.matched_keywords.slice(0, 2).join(",")} · ~{wb.estimated_tokens}t)
                        </span>
                      </span>
                    ))}
                  </div>
                </PixelBox>
              )}

              {/* L1 - L6 Cards */}
              {preview.layers.map((layer) => {
                const collapsed = !!collapsedLayers[layer.layer];
                const badgeClass = LAYER_COLORS[layer.layer] ?? "bg-px-panel-alt text-px-gold";
                return (
                  <PixelBox key={layer.layer} variant="subtle" className="overflow-hidden">
                    <button
                      type="button"
                      onClick={() => toggleLayer(layer.layer)}
                      className="w-full px-3 py-2 bg-px-panel-alt border-b border-px-border flex items-center justify-between text-left hover:bg-px-panel"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <span className={`px-1.5 py-0.5 text-[11px] font-bold shrink-0 ${badgeClass}`}>
                          {layer.layer}
                        </span>
                        <span className="text-xs font-bold text-px-text truncate">
                          {layer.title}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 shrink-0 text-xs text-px-muted">
                        <span className="text-px-gold">≈ {layer.estimated_tokens} tok</span>
                        <span>{collapsed ? "▸" : "▾"}</span>
                      </div>
                    </button>
                    {!collapsed && (
                      <pre className="p-3 text-xs text-px-text/90 whitespace-pre-wrap break-words font-sans leading-relaxed max-h-72 overflow-y-auto bg-px-bg/70">
                        {layer.content}
                      </pre>
                    )}
                  </PixelBox>
                );
              })}
            </>
          )}

          {preview && viewMode === "raw" && (
            <PixelBox variant="subtle" className="p-3">
              <pre className="text-xs font-mono text-px-text whitespace-pre-wrap break-words leading-relaxed">
                {JSON.stringify(preview.messages, null, 2)}
              </pre>
            </PixelBox>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between border-t-2 border-px-border px-4 py-2.5 bg-px-panel-alt">
          <span className="text-xs text-px-muted">
            提示：中文按约 1.6 token/字粗估，实际消耗以对应模型分词器为准
          </span>
          <PixelButton variant="secondary" onClick={onClose}>
            关闭
          </PixelButton>
        </div>
      </PixelBox>
    </div>
  );
}

import { useEffect, useState } from "react";
import {
  api,
  type CritiqueAnalyzeResponse,
  type CritiqueMode,
  type MessageItem,
} from "../../api/client";
import { useGameStore } from "../../store/gameStore";
import { PixelBox } from "../pixel/PixelBox";
import { PixelButton } from "../pixel/PixelButton";

interface CritiqueModalProps {
  open: boolean;
  message: MessageItem | null;
  onClose: () => void;
}

export function CritiqueModal({ open, message, onClose }: CritiqueModalProps) {
  const { currentSaveId, applyCritique, saves } = useGameStore();

  const [mode, setMode] = useState<CritiqueMode>("rewrite_current");
  const [feedback, setFeedback] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [applying, setApplying] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [plan, setPlan] = useState<CritiqueAnalyzeResponse | null>(null);

  // User-editable & checkable state for the previewed patches
  const [directiveDraft, setDirectiveDraft] = useState("");
  const [selectedMemIdx, setSelectedMemIdx] = useState<Record<number, boolean>>({});
  const [selectedWbIdx, setSelectedWbIdx] = useState<Record<number, boolean>>({});
  const [selectedNpcIdx, setSelectedNpcIdx] = useState<Record<number, boolean>>({});
  const [applyCharPatch, setApplyCharPatch] = useState(true);

  useEffect(() => {
    if (open) {
      setMode(message?.can_rewrite ? "rewrite_current" : "next_turn");
      setFeedback("");
      setPlan(null);
      setErr(null);
      setDirectiveDraft("");
      setSelectedMemIdx({});
      setSelectedWbIdx({});
      setSelectedNpcIdx({});
      setApplyCharPatch(true);
    }
  }, [open, message?.id, message?.can_rewrite]);

  if (!open || !message || !currentSaveId) return null;

  const laterTurns = Math.max(0, (saves.find((s) => s.id === currentSaveId)?.current_turn ?? 0) - message.turn_index);
  const handleAnalyze = async () => {
    if (!feedback.trim()) return;
    setAnalyzing(true);
    setErr(null);
    try {
      const res = await api.critiqueAnalyze(currentSaveId, {
        message_id: message.id,
        feedback: feedback.trim(),
        mode,
      });
      setPlan(res);
      setDirectiveDraft(res.rewrite_directive);
      const memSel: Record<number, boolean> = {};
      res.memory_patches.forEach((_, idx) => {
        memSel[idx] = true;
      });
      setSelectedMemIdx(memSel);
      const wbSel: Record<number, boolean> = {};
      res.worldbook_patches.forEach((_, idx) => {
        wbSel[idx] = true;
      });
      setSelectedWbIdx(wbSel);
      const npcSel: Record<number, boolean> = {};
      res.npc_patches.forEach((_, idx) => {
        npcSel[idx] = true;
      });
      setSelectedNpcIdx(npcSel);
      setApplyCharPatch(Boolean(res.character_patch));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "分析评价失败");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleConfirmApply = async () => {
    if (!plan) return;
    if (mode === "rewrite_current" && (!message.can_rewrite || (laterTurns > 0 &&
      !window.confirm(`重写成功后，将移除本回合之后的 ${laterTurns} 个回合。确认继续？`)))) return;
    setApplying(true);
    setErr(null);
    try {
      await applyCritique({
        message_id: plan.message_id,
        mode,
        rewrite_directive: directiveDraft.trim(),
        memory_patches: plan.memory_patches.filter((_, i) => selectedMemIdx[i]),
        worldbook_patches: plan.worldbook_patches.filter((_, i) => selectedWbIdx[i]),
        character_patch: applyCharPatch ? plan.character_patch : null,
        npc_patches: plan.npc_patches.filter((_, i) => selectedNpcIdx[i]),
      });
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "应用纠偏失败");
    } finally {
      setApplying(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <PixelBox variant="gold" className="w-full max-w-3xl max-h-[90vh] flex flex-col">
        <div className="flex items-center justify-between border-b-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <div>
            <h2 className="text-base font-bold text-px-gold">
              评价与纠偏（回合 #{message.turn_index}）
            </h2>
          </div>
          <PixelButton size="sm" variant="ghost" onClick={onClose}>
            ✕
          </PixelButton>
        </div>

        <div className="overflow-y-auto p-4 space-y-3.5 text-xs">
          {/* Mode Selector */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <button
              type="button"
              disabled={!message.can_rewrite}
              onClick={() => setMode("rewrite_current")}
              className={`text-left p-2.5 border-2 transition-colors ${
                mode === "rewrite_current"
                  ? "border-px-gold bg-px-panel-alt text-px-text"
                  : "border-px-border bg-px-bg text-px-muted hover:border-px-highlight"
              }`}
            >
              <div className="font-bold text-px-gold">① 当场重写本回合正文</div>
              <div className="text-[11px] mt-0.5">
                {message.can_rewrite
                  ? "新正文生成成功后才替换本回合并移除后续剧情。生成失败时保留原记录。"
                  : "未保留回合前快照，仅支持下回合纠偏。"}
              </div>
            </button>
            <button
              type="button"
              onClick={() => setMode("next_turn")}
              className={`text-left p-2.5 border-2 transition-colors ${
                mode === "next_turn"
                  ? "border-px-gold bg-px-panel-alt text-px-text"
                  : "border-px-border bg-px-bg text-px-muted hover:border-px-highlight"
              }`}
            >
              <div className="font-bold text-px-gold">② 保留本回合 · 下回合自然纠偏</div>
              <div className="text-[11px] mt-0.5">
                立即修补记忆/世界书/档案，并将纠偏要点写入下一回合最高优先级 L1 指令
              </div>
            </button>
          </div>

          {/* Target narrative preview */}
          <div className="p-2.5 bg-px-bg border border-px-border max-h-24 overflow-y-auto text-[11px] text-px-muted">
            <span className="font-bold text-px-text">原正文节选：</span>
            {message.content.slice(0, 260)}
            {message.content.length > 260 ? "…" : ""}
          </div>

          {/* Feedback Input */}
          <label className="block space-y-1">
            <span className="font-bold text-px-gold">输入你的评价 / 指出哪里不合理 *</span>
            <textarea
              rows={3}
              value={feedback}
              onChange={(e) => setFeedback(e.target.value)}
              placeholder="上一回合我已经交出了魂导器，请修正本回合的物品记录。"
              className="pixel-input w-full p-2.5 text-sm"
            />
          </label>

          <div className="flex justify-end">
            <PixelButton
              variant="primary"
              disabled={analyzing || feedback.trim().length < 2}
              onClick={() => void handleAnalyze()}
            >
              {analyzing ? "✦ 后台 AI 正在诊断与起草修正方案..." : plan ? "↻ 重新生成修正方案" : "✦ 生成修正预览方案"}
            </PixelButton>
          </div>

          {err && (
            <div className="p-2.5 bg-px-danger/15 border-2 border-px-danger text-px-danger font-bold">
              ⚠ {err}
            </div>
          )}

          {/* Analyzed Patch Preview */}
          {plan && (
            <div className="space-y-3 pt-2 border-t-2 border-px-border">
              <div className="p-2.5 bg-px-panel-alt border border-px-gold/60 space-y-1">
                <div className="font-bold text-px-gold">
                  ✦ AI 问题诊断 {plan.used_fallback && <span className="text-[10px] text-px-muted font-normal">[本地回退方案]</span>}
                </div>
                <div className="text-px-text leading-relaxed">{plan.diagnosis}</div>
              </div>

              <label className="block space-y-1">
                <span className="font-bold text-px-gold">
                  正文纠偏指令（可自由微调，{mode === "rewrite_current" ? "将用于当场重写本回合" : "将注入下一回合 L1"}）
                </span>
                <textarea
                  rows={3}
                  value={directiveDraft}
                  onChange={(e) => setDirectiveDraft(e.target.value)}
                  className="pixel-input w-full p-2 text-xs"
                />
              </label>

              {/* Memory Patches */}
              {plan.memory_patches.length > 0 && (
                <div className="space-y-1.5">
                  <div className="font-bold text-px-gold">
                    🧠 建议修改 / 新增记忆（{plan.memory_patches.length} 项，勾选以应用）
                  </div>
                  {plan.memory_patches.map((mp, idx) => (
                    <label
                      key={idx}
                      className="flex items-start gap-2 p-2.5 bg-px-bg border border-px-border cursor-pointer hover:border-px-gold"
                    >
                      <input
                        type="checkbox"
                        checked={Boolean(selectedMemIdx[idx])}
                        onChange={(e) =>
                          setSelectedMemIdx((prev) => ({ ...prev, [idx]: e.target.checked }))
                        }
                        className="accent-px-gold mt-0.5"
                      />
                      <div className="space-y-0.5 flex-1 min-w-0">
                        <div className="flex items-center gap-1.5 font-bold text-px-text">
                          <span className="px-1 py-0.2 text-[10px] bg-px-panel-alt border border-px-gold/50 text-px-gold">
                            {mp.action === "update" ? `修改 #${mp.memory_id}` : mp.action === "delete" ? `删除 #${mp.memory_id}` : "新增"} · {mp.memory_type}
                          </span>
                          {mp.reason && <span className="text-[11px] text-px-muted font-normal">{mp.reason}</span>}
                        </div>
                        {mp.summary_text && <div className="text-px-text/90">{mp.summary_text}</div>}
                      </div>
                    </label>
                  ))}
                </div>
              )}

              {/* Worldbook Patches */}
              {plan.worldbook_patches.length > 0 && (
                <div className="space-y-1.5">
                  <div className="font-bold text-px-gold">
                    📚 建议修正当前存档世界书（{plan.worldbook_patches.length} 项，不影响全局模板）
                  </div>
                  {plan.worldbook_patches.map((wp, idx) => (
                    <label
                      key={idx}
                      className="flex items-start gap-2 p-2.5 bg-px-bg border border-px-border cursor-pointer hover:border-px-gold"
                    >
                      <input
                        type="checkbox"
                        checked={Boolean(selectedWbIdx[idx])}
                        onChange={(e) =>
                          setSelectedWbIdx((prev) => ({ ...prev, [idx]: e.target.checked }))
                        }
                        className="accent-px-gold mt-0.5"
                      />
                      <div className="space-y-0.5 flex-1 min-w-0">
                        <div className="font-bold text-px-text">
                          [{wp.action === "update" ? "更新" : "新增"} · {wp.layer}] 《{wp.title}》
                          {wp.reason && <span className="ml-1.5 text-[11px] text-px-muted font-normal">{wp.reason}</span>}
                        </div>
                        <div className="text-px-text/85 whitespace-pre-wrap">{wp.content}</div>
                      </div>
                    </label>
                  ))}
                </div>
              )}

              {/* Character Patch */}
              {plan.character_patch && (
                <label className="flex items-start gap-2 p-2.5 bg-px-bg border border-px-border cursor-pointer hover:border-px-gold">
                  <input
                    type="checkbox"
                    checked={applyCharPatch}
                    onChange={(e) => setApplyCharPatch(e.target.checked)}
                    className="accent-px-gold mt-0.5"
                  />
                  <div className="space-y-0.5 flex-1">
                    <div className="font-bold text-px-gold">
                      🧑 主角档案修正：{plan.character_patch.summary_note || "补充长设定/状态标签"}
                    </div>
                    {plan.character_patch.long_lore_append && (
                      <div className="text-px-text/85">{plan.character_patch.long_lore_append}</div>
                    )}
                  </div>
                </label>
              )}

              {/* NPC Patches */}
              {plan.npc_patches.length > 0 && (
                <div className="space-y-1.5">
                  <div className="font-bold text-px-gold">👥 建议修正 NPC 档案（{plan.npc_patches.length} 项）</div>
                  {plan.npc_patches.map((np, idx) => (
                    <label
                      key={idx}
                      className="flex items-start gap-2 p-2.5 bg-px-bg border border-px-border cursor-pointer hover:border-px-gold"
                    >
                      <input
                        type="checkbox"
                        checked={Boolean(selectedNpcIdx[idx])}
                        onChange={(e) =>
                          setSelectedNpcIdx((prev) => ({ ...prev, [idx]: e.target.checked }))
                        }
                        className="accent-px-gold mt-0.5"
                      />
                      <div className="space-y-0.5 flex-1">
                        <div className="font-bold text-px-text">
                          {np.name}
                          {np.reason && <span className="ml-1.5 text-[11px] text-px-muted font-normal">{np.reason}</span>}
                        </div>
                        <div className="text-px-text/85">
                          {[
                            np.identity ? `身份:${np.identity}` : "",
                            np.power_desc ? `实力:${np.power_desc}` : "",
                            np.relationship ? `关系:${np.relationship}` : "",
                            np.life_status ? `状态:${np.life_status}` : "",
                            np.notes_append ? `补充:${np.notes_append}` : "",
                          ]
                            .filter(Boolean)
                            .join(" | ")}
                        </div>
                      </div>
                    </label>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="flex items-center justify-between border-t-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <span className="text-xs text-px-muted">
            {plan ? "请核对上方勾选的改动后确认应用" : "先输入问题并生成修正预览方案"}
          </span>
          <div className="flex gap-2">
            <PixelButton variant="secondary" onClick={onClose}>
              取消
            </PixelButton>
            {plan && (
              <PixelButton
                variant="primary"
                disabled={applying}
                onClick={() => void handleConfirmApply()}
              >
                {applying
                  ? "应用中..."
                  : mode === "rewrite_current"
                    ? "✓ 确认修正并当场重写本回合"
                    : "✓ 确认修正并写入下回合纠偏"}
              </PixelButton>
            )}
          </div>
        </div>
      </PixelBox>
    </div>
  );
}

import { useEffect, useState } from "react";
import { api, type AgentRole, type ApiProfileItem } from "../../api/client";
import { useGameStore } from "../../store/gameStore";
import { PixelBox } from "../pixel/PixelBox";
import { PixelButton } from "../pixel/PixelButton";

const ROLE_META: Record<AgentRole, { label: string; desc: string }> = {
  default: {
    label: "默认主模型 (Default)",
    desc: "必填。其余未单独启用的 Agent 角色将自动回退复用此配置。",
  },
  narrator: {
    label: "叙事作家 (Narrator)",
    desc: "每回合实时流式生成沉浸式剧情正文，推荐文笔好的主力模型。",
  },
  state_clerk: {
    label: "状态裁判 (State Clerk)",
    desc: "正文结束后异步结算数值补丁、剩余魂力与修炼进度，推荐轻量高速模型。",
  },
  world_director: {
    label: "世界推演与导演 (World & Director)",
    desc: "后台推演大小剧情节点、蝴蝶效应与活大纲，推荐逻辑推理强的模型。",
  },
  danmaku: {
    label: "回合弹幕（可选）",
    desc: "正文后并行生成玩梗吐槽弹幕，未配时自动回退至状态裁判或默认模型。",
  },
};

interface ModelListState {
  loading: boolean;
  models: string[];
  error: string | null;
  filter: string;
  manualMode: boolean;
}

interface ApiConfigModalProps {
  open: boolean;
  onClose: () => void;
}

export function ApiConfigModal({ open, onClose }: ApiConfigModalProps) {
  const { profiles, saveProfiles } = useGameStore();
  const [draft, setDraft] = useState<ApiProfileItem[]>([]);
  const [modelStates, setModelStates] = useState<Record<string, ModelListState>>({});
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const fetchModelsForRole = async (item: ApiProfileItem) => {
    if (!item.api_key.trim() && !item.base_url.trim()) return;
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
        role: item.role,
      });
      setModelStates((prev) => ({
        ...prev,
        [item.role]: {
          loading: false,
          models: res.models,
          error: res.error,
          filter: prev[item.role]?.filter ?? "",
          manualMode: res.models.length === 0 ? true : false,
        },
      }));
      // Auto-select first model only if current model_name is empty and list is non-empty
      if (res.models.length > 0 && !item.model_name.trim()) {
        setDraft((prev) =>
          prev.map((p) =>
            p.role === item.role && !p.model_name.trim() ? { ...p, model_name: res.models[0] } : p,
          ),
        );
      }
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

  useEffect(() => {
    if (open) {
      const cloned = profiles.map((p) => ({ ...p, extra_params: { ...p.extra_params } }));
      setDraft(cloned);
      setNotice(null);
      setModelStates({});
      // Automatically read model list for active profiles that already have base_url or api_key
      cloned.forEach((p) => {
        if ((p.role === "default" || p.enabled) && (p.api_key.trim() || p.base_url.trim())) {
          void fetchModelsForRole(p);
        }
      });
    }
  }, [open, profiles]);

  if (!open) return null;

  const updateField = (role: AgentRole, patch: Partial<ApiProfileItem>) => {
    setDraft((prev) => prev.map((p) => (p.role === role ? { ...p, ...patch } : p)));
  };

  const updateModelUi = (role: AgentRole, patch: Partial<ModelListState>) => {
    setModelStates((prev) => ({
      ...prev,
      [role]: {
        loading: prev[role]?.loading ?? false,
        models: prev[role]?.models ?? [],
        error: prev[role]?.error ?? null,
        filter: prev[role]?.filter ?? "",
        manualMode: prev[role]?.manualMode ?? false,
        ...patch,
      },
    }));
  };

  const handleSave = async () => {
    setSaving(true);
    setNotice(null);
    try {
      await saveProfiles(draft);
      setNotice("配置已保存到本地 SQLite 数据库。");
      setTimeout(() => onClose(), 450);
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <PixelBox variant="gold" className="w-full max-w-2xl max-h-[88vh] flex flex-col">
        <div className="flex items-center justify-between border-b-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <div>
            <h2 className="text-base font-bold text-px-gold tracking-wide">
              多 Agent API 路由配置
            </h2>
            <p className="text-xs text-px-muted mt-0.5">
              兼容 OpenAI 协议 · 填写 Base URL 与 API Key 后自动读取该接口可用模型列表
            </p>
          </div>
          <PixelButton size="sm" variant="ghost" onClick={onClose}>
            ✕
          </PixelButton>
        </div>

        <div className="overflow-y-auto p-4 space-y-4">
          {draft.map((item) => {
            const meta = ROLE_META[item.role];
            const isDefault = item.role === "default";
            const active = isDefault || item.enabled;
            const ms = modelStates[item.role];
            const rawModels = ms?.models ?? [];
            const filterText = (ms?.filter ?? "").trim().toLowerCase();
            const filteredModels = filterText
              ? rawModels.filter((m) => m.toLowerCase().includes(filterText))
              : rawModels;
            const hasList = rawModels.length > 0;
            const showManual = ms?.manualMode || !hasList;

            return (
              <PixelBox key={item.role} variant="subtle" className="p-3 space-y-2.5">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="text-sm font-bold text-px-text">{meta.label}</div>
                    <div className="text-xs text-px-muted mt-0.5">{meta.desc}</div>
                  </div>
                  {!isDefault && (
                    <label className="inline-flex items-center gap-1.5 text-xs text-px-gold cursor-pointer shrink-0 select-none">
                      <input
                        type="checkbox"
                        checked={item.enabled}
                        onChange={(e) => {
                          const checked = e.target.checked;
                          updateField(item.role, { enabled: checked });
                          if (checked && (item.api_key.trim() || item.base_url.trim())) {
                            void fetchModelsForRole({ ...item, enabled: true });
                          }
                        }}
                        className="accent-px-gold"
                      />
                      独立配置
                    </label>
                  )}
                </div>

                {active && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
                    <label className="block sm:col-span-2">
                      <span className="text-xs text-px-muted">Base URL（留空默认 OpenAI 官方）</span>
                      <input
                        type="text"
                        value={item.base_url}
                        onChange={(e) => updateField(item.role, { base_url: e.target.value })}
                        onBlur={() => {
                          if (item.api_key.trim() || item.base_url.trim()) {
                            void fetchModelsForRole(item);
                          }
                        }}
                        placeholder="例如：https://api.deepseek.com/v1 或 http://127.0.0.1:11434/v1"
                        className="pixel-input w-full mt-1 px-2.5 py-1.5 text-sm"
                      />
                    </label>
                    <label className="block sm:col-span-2">
                      <span className="text-xs text-px-muted">API Key</span>
                      <input
                        type="password"
                        value={item.api_key}
                        onChange={(e) => updateField(item.role, { api_key: e.target.value })}
                        onBlur={() => {
                          if (item.api_key.trim() || item.base_url.trim()) {
                            void fetchModelsForRole(item);
                          }
                        }}
                        placeholder="sk-..."
                        className="pixel-input w-full mt-1 px-2.5 py-1.5 text-sm"
                      />
                    </label>

                    <div className="sm:col-span-2 space-y-1.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs text-px-muted">
                          调用模型
                          {hasList && (
                            <span className="ml-1.5 text-[11px] text-px-ok">
                              (已读取 {rawModels.length} 个可用模型)
                            </span>
                          )}
                        </span>
                        <div className="flex items-center gap-1.5">
                          {hasList && (
                            <button
                              type="button"
                              onClick={() =>
                                updateModelUi(item.role, { manualMode: !ms?.manualMode })
                              }
                              className="text-[11px] text-px-muted hover:text-px-gold underline"
                            >
                              {ms?.manualMode ? "切回下拉选择" : "改为手动输入"}
                            </button>
                          )}
                          <PixelButton
                            type="button"
                            size="sm"
                            variant="secondary"
                            disabled={ms?.loading || (!item.api_key.trim() && !item.base_url.trim())}
                            onClick={() => void fetchModelsForRole(item)}
                          >
                            {ms?.loading ? "读取中..." : "↻ 读取模型列表"}
                          </PixelButton>
                        </div>
                      </div>

                      {!showManual ? (
                        <div className="space-y-1.5">
                          {rawModels.length > 10 && (
                            <input
                              type="text"
                              value={ms?.filter ?? ""}
                              onChange={(e) => updateModelUi(item.role, { filter: e.target.value })}
                              placeholder="搜索过滤模型名（如 deepseek / gpt / claude / gemini）..."
                              className="pixel-input w-full px-2.5 py-1 text-xs"
                            />
                          )}
                          <select
                            value={item.model_name}
                            onChange={(e) => updateField(item.role, { model_name: e.target.value })}
                            className="pixel-input w-full px-2.5 py-1.5 text-sm"
                          >
                            {!item.model_name && <option value="">— 请选择模型 —</option>}
                            {item.model_name && !rawModels.includes(item.model_name) && (
                              <option value={item.model_name}>
                                {item.model_name}（当前已填）
                              </option>
                            )}
                            {filteredModels.map((mid) => (
                              <option key={mid} value={mid}>
                                {mid}
                              </option>
                            ))}
                          </select>
                        </div>
                      ) : (
                        <input
                          type="text"
                          value={item.model_name}
                          onChange={(e) => updateField(item.role, { model_name: e.target.value })}
                          placeholder="可点击上方「读取模型列表」，或手动输入如 deepseek-chat / gpt-4o"
                          className="pixel-input w-full px-2.5 py-1.5 text-sm"
                        />
                      )}

                      {ms?.error && (
                        <div className="text-[11px] text-px-gold leading-snug">⚠ {ms.error}</div>
                      )}
                    </div>
                  </div>
                )}
              </PixelBox>
            );
          })}
        </div>

        <div className="flex items-center justify-between border-t-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <span className="text-xs text-px-gold">{notice ?? ""}</span>
          <div className="flex gap-2">
            <PixelButton variant="secondary" onClick={onClose}>
              取消
            </PixelButton>
            <PixelButton variant="primary" disabled={saving} onClick={handleSave}>
              {saving ? "保存中..." : "保存配置"}
            </PixelButton>
          </div>
        </div>
      </PixelBox>
    </div>
  );
}

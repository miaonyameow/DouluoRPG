import {Manager} from "../../mods/Manager";
import {Slot} from "../../mods/Slot";
import { getFrontendMod } from "../../mods/registry";
import { Crest } from "../Journal";
import { ERA_SHORT } from "../../era";
import { ModDetails } from "./ModDetails";
import { useMemo, useState } from "react";
import type { ModManifest } from "../../api/client";
import { useGameStore } from "../../store/gameStore";
import { PixelBox } from "../pixel/PixelBox";
import { PixelButton } from "../pixel/PixelButton";

interface ModManagerModalProps {
  open: boolean;
  onClose: () => void;
}

const CATEGORY_TABS: Array<{ key: string; label: string }> = [
  { key: "all", label: "全部 MOD" },
  { key: "power_system", label: "力量体系" },
  { key: "character_rewrite", label: "人物改写" },
  { key: "world_rule", label: "世界规则" },
  { key: "ui_utility", label: "辅助体验" },
];

const CATEGORY_LABEL_MAP: Record<string, string> = {
  power_system: "力量体系",
  character_rewrite: "人物改写",
  world_rule: "世界规则",
  ui_utility: "辅助体验",
};

export function ModManagerModal({ open, onClose }: ModManagerModalProps) {
  const {
    saves,
    currentSaveId,
    availableMods,
    enableModForCurrentSave,
    disableModForCurrentSave,
    openModModal,
  } = useGameStore();
  const [categoryTab, setCategoryTab] = useState<string>("all");
  const [busyId, setBusyId] = useState<string | null>(null);
  const [applyRecStyle, setApplyRecStyle] = useState<Record<string, boolean>>({});
  const [err, setErr] = useState<string | null>(null);
  const [pendingSoftConfirm, setPendingSoftConfirm] = useState<{
    mod: ModManifest;
    conflicts: Array<{ name: string; note: string }>;
  } | null>(null);

  const filteredMods = useMemo(() => {
    if (categoryTab === "all") return availableMods;
    return availableMods.filter((m) => m.category === categoryTab);
  }, [availableMods, categoryTab]);

  const groupedMods = useMemo(() => {
    const groups = new Map<string, ModManifest[]>();
    for (const m of filteredMods) {
      const cat = m.category || "power_system";
      const arr = groups.get(cat) ?? [];
      arr.push(m);
      groups.set(cat, arr);
    }
    return Array.from(groups.entries());
  }, [filteredMods]);

  if (!open) return null;

  const currentSave = saves.find((s) => s.id === currentSaveId);
  const enabledMods = currentSave?.enabled_mods ?? [];

  const doEnable = async (modId: string) => {
    setBusyId(modId);
    setErr(null);
    setPendingSoftConfirm(null);
    try {
      await enableModForCurrentSave(modId, {
        apply_recommended_settings: applyRecStyle[modId] ?? true,
      });
    } catch (e) {
      setErr(e instanceof Error ? e.message : "启用 MOD 失败");
    } finally {
      setBusyId(null);
    }
  };

  const handleEnableClick = (mod: ModManifest) => {
    const softIds = (mod.soft_conflicts_with ?? []).filter((cid) => enabledMods.includes(cid));
    if (softIds.length > 0) {
      const conflicts = softIds.map((cid) => {
        const other = availableMods.find((m) => m.id === cid);
        return {
          name: other?.name ?? cid,
          note: mod.conflict_notes?.[cid] ?? "两者机制或体系可能存在冲突，同时启用可能影响体验。",
        };
      });
      setPendingSoftConfirm({ mod, conflicts });
      return;
    }
    void doEnable(mod.id);
  };

  const handleDisable = async (modId: string) => {
    if (!window.confirm("停用会暂停 MOD 规则，并保留已有角色数据、人物、记忆和世界线改写。若要撤销整个改写，请回溯至启用前的有效快照。确定停用？")) return;
    setBusyId(modId);
    setErr(null);
    try {
      await disableModForCurrentSave(modId);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "停用 MOD 失败");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <PixelBox variant="gold" className="w-full max-w-3xl max-h-[88vh] flex flex-col">
        <div className="flex items-center justify-between border-b-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <h2 className="text-base font-bold text-px-gold">管理 MOD</h2>
          <PixelButton aria-label="关闭 MOD 管理" size="sm" variant="ghost" onClick={onClose}>
            ✕
          </PixelButton>
        </div>

        <Slot name="settings"/>
    {/* Category Filter Tabs */}
        <div className="flex flex-wrap items-center gap-1.5 px-4 py-2 border-b-2 border-px-border bg-px-bg">
          {CATEGORY_TABS.map((t) => {
            const cnt =
              t.key === "all"
                ? availableMods.length
                : availableMods.filter((m) => m.category === t.key).length;
            if (!cnt && t.key !== "all" && t.key !== categoryTab) return null;
            return (
              <PixelButton
                key={t.key}
                size="sm"
                variant={categoryTab === t.key ? "primary" : "secondary"}
                onClick={() => setCategoryTab(t.key)}
              >
                {t.label} ({cnt})
              </PixelButton>
            );
          })}
        </div>

        <div className="overflow-y-auto p-4 space-y-4 text-xs">
          <Manager/>
          {!currentSave && (
            <div className="p-3 bg-px-bg border border-px-border text-px-muted">
              请先载入存档，或在新建冒险时选择 MOD。
            </div>
          )}

          {err && (
            <div className="p-2.5 bg-px-danger/15 border-2 border-px-danger text-px-danger font-bold">
              ⚠ {err}
            </div>
          )}

          {/* Soft-Conflict Confirmation Banner */}
          {pendingSoftConfirm && (
            <PixelBox variant="gold" className="p-3.5 bg-px-gold/10 border-px-gold/40 space-y-2.5">
              <div className="text-sm font-bold text-px-gold">
                ⚠ 检测到「可能冲突」MOD，是否仍要同时启用？
              </div>
              <p className="text-xs text-px-gold leading-relaxed">
                你正准备启用「<strong>{pendingSoftConfirm.mod.name}</strong>」，它与当前已启用的以下 MOD 存在潜在冲突：
              </p>
              <ul className="space-y-1 text-xs text-px-gold">
                {pendingSoftConfirm.conflicts.map((c, i) => (
                  <li key={i} className="p-2 bg-px-bg border border-px-gold/40">
                    <strong>• {c.name}</strong>：{c.note}
                  </li>
                ))}
              </ul>
              <div className="flex justify-end gap-2 pt-1">
                <PixelButton size="sm" variant="secondary" onClick={() => setPendingSoftConfirm(null)}>
                  取消启用
                </PixelButton>
                <PixelButton
                  size="sm"
                  variant="danger"
                  onClick={() => void doEnable(pendingSoftConfirm.mod.id)}
                >
                  知晓风险，仍要同时启用
                </PixelButton>
              </div>
            </PixelBox>
          )}

          {groupedMods.length === 0 ? (
            <div className="p-6 text-center text-px-muted border border-px-border bg-px-bg">
              该分类下暂无可用 MOD。
            </div>
          ) : (
            groupedMods.map(([catKey, mods]) => (
              <div key={catKey} className="space-y-2.5">
                <div className="flex items-center gap-2 border-b border-px-border/70 pb-1">
                  <span className="font-bold text-sm text-px-gold">
                    {CATEGORY_LABEL_MAP[catKey] ?? catKey}
                  </span>
                  <span className="text-[11px] text-px-muted">({mods.length} 个)</span>
                </div>

                {mods.map((mod) => {
                  const isEnabled = enabledMods.includes(mod.id);
                  const journal = getFrontendMod(mod.id)?.journal;
                  const hardConflictNames = (mod.conflicts_with ?? [])
                    .filter((cid) => enabledMods.includes(cid))
                    .map((cid) => availableMods.find((m) => m.id === cid)?.short_name ?? cid);
                  const hasHardConflict = !isEnabled && hardConflictNames.length > 0;

                  const allSoftNames = (mod.soft_conflicts_with ?? []).map(
                    (cid) => availableMods.find((m) => m.id === cid)?.short_name ?? cid,
                  );
                  const activeSoftNames = (mod.soft_conflicts_with ?? [])
                    .filter((cid) => enabledMods.includes(cid))
                    .map((cid) => availableMods.find((m) => m.id === cid)?.short_name ?? cid);

                  const hasRec = Boolean(mod.recommended_pov || mod.recommended_writing_style);
                  const eraMismatch =
                    Boolean(currentSave) &&
                    (mod.era_scope?.length ?? 0) > 0 &&
                    !mod.era_scope!.includes(currentSave!.era);

                  return (
                    <div
                      key={mod.id}
                      data-volume={journal?.icon}
                      className={`v-catalog p-3 border rounded-md transition-colors space-y-1 ${
                        isEnabled
                          ? "bg-px-panel border-px-highlight/60"
                          : "bg-px-bg/85 border-px-border"
                      }`}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="space-y-1 min-w-[120px] flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            {journal && <Crest icon={journal.icon}/>}
                            <h3 className="text-sm">{mod.short_name || mod.name}</h3>
                            {isEnabled && <small className="text-px-ok">已启用</small>}
                          </div>
                          {(isEnabled || !activeSoftNames.length) && allSoftNames.length>0 &&
                            <p className="text-xs text-px-gold">可能冲突 · {allSoftNames.join("、")}</p>}
                        </div>

                        <div className="flex items-center gap-1.5 shrink-0">
                          {isEnabled && mod.has_special_ui && (
                            <PixelButton
                              size="sm"
                              variant="primary"
                              onClick={() => {
                                onClose();
                                openModModal(mod.id);
                              }}
                            >
                              {journal?"打开"+journal.label:"打开面板"}
                            </PixelButton>
                          )}
                          {currentSave &&
                            (isEnabled ? (
                              <PixelButton
                                size="sm"
                                variant="ghost"
                                disabled={busyId === mod.id}
                                onClick={() => void handleDisable(mod.id)}
                              >
                                {busyId === mod.id ? "停用中..." : "停用"}
                              </PixelButton>
                            ) : (
                              <PixelButton
                                size="sm"
                                variant={activeSoftNames.length > 0 ? "secondary" : "primary"}
                                disabled={busyId === mod.id || hasHardConflict}
                                onClick={() => handleEnableClick(mod)}
                              >
                                {busyId === mod.id
                                  ? "启用中..."
                                  : activeSoftNames.length > 0
                                    ? "⚠ 叠开启用"
                                    : "启用"}
                              </PixelButton>
                            ))}
                        </div>
                      </div>

                      <ModDetails mod={mod}/>
                        {!isEnabled && currentSave && hasRec && (
                          <label className="inline-flex items-center gap-1.5 text-[11px] text-px-gold cursor-pointer">
                            <input
                              type="checkbox"
                              checked={applyRecStyle[mod.id] ?? true}
                              onChange={(e) =>
                                setApplyRecStyle((prev) => ({
                                  ...prev,
                                  [mod.id]: e.target.checked,
                                }))
                              }
                              className="accent-px-gold"
                            />
                            启用时同步应用推荐人称/文风
                          </label>
                        )}

                      {eraMismatch && (
                        <div className="text-[11px] text-px-gold">
                          时代不匹配 · 适用{mod.era_scope?.map(key=>ERA_SHORT[key] ?? key).join("、")}
                        </div>
                      )}
                      {hasHardConflict && (
                        <div className="text-[11px] text-px-danger font-bold">
                          ⛔ 与当前已启用 MOD 严格互斥，不可同时启用：{hardConflictNames.join("、")}
                        </div>
                      )}
                      {!isEnabled && activeSoftNames.length > 0 && (
                        <div className="text-[11px] text-px-gold font-bold">
                          当前冲突 · {activeSoftNames.join("、")}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            ))
          )}

        </div>
      </PixelBox>
    </div>
  );
}

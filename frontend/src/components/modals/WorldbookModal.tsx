import { useEffect, useState } from "react";
import {
  api,
  type CanonLoreSearchResponse,
  type WorldbookEntryItem,
  type WorldbookEntryPayload,
  type WorldbookEraScope,
  type WorldbookLayer,
  type WorldbookVisibility,
} from "../../api/client";
import { useGameStore } from "../../store/gameStore";
import { PixelBox } from "../pixel/PixelBox";
import { PixelButton } from "../pixel/PixelButton";

interface WorldbookModalProps {
  open: boolean;
  onClose: () => void;
}

const LAYER_LABEL: Record<WorldbookLayer, string> = {
  universe: "宇宙法则",
  era: "时代总纲",
  dynamic: "动态词条",
};

const ERA_LABEL: Record<string, string> = {
  all: "全时代通用",
  douluo_1: "斗一",
  douluo_2: "斗二",
  douluo_3: "斗三",
  douluo_4: "斗四",
  god_realm: "神界/外传",
};

const VIS_LABEL: Record<WorldbookVisibility, string> = {
  public: "公开常识",
  hidden_in_d1_d2: "斗一/斗二隐秘",
  secret_truth: "后台隐秘真相",
};

const EMPTY_FORM: WorldbookEntryPayload = {
  save_id: null,
  layer: "dynamic",
  era_scope: "all",
  era_visibility: "public",
  title: "",
  keywords: [],
  content: "",
  enabled: true,
  priority: 100,
};

export function WorldbookModal({ open, onClose }: WorldbookModalProps) {
  const { currentSaveId, saves } = useGameStore();
  const currentSave = saves.find((s) => s.id === currentSaveId);

  const [tab, setTab] = useState<"entries" | "lore_db" | "import_export">("entries");
  const [scope, setScope] = useState<"merged" | "global" | "save_only">("merged");
  const [layerFilter, setLayerFilter] = useState<string>("all");
  const [eraFilter, setEraFilter] = useState<string>("all");
  const [searchQ, setSearchQ] = useState("");
  const [entries, setEntries] = useState<WorldbookEntryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Editor state
  const [editorOpen, setEditorOpen] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState<WorldbookEntryPayload>(EMPTY_FORM);
  const [keywordsText, setKeywordsText] = useState("");

  // Import/Export JSON state
  const [importJsonText, setImportJsonText] = useState("");
  const [importTargetSave, setImportTargetSave] = useState(false);

  // Canon Lore DB (18M-char douluo_lore.db) Search state
  const [loreQ, setLoreQ] = useState("冰碧帝皇蝎");
  const [loreEra, setLoreEra] = useState<string>("all");
  const [loreProgress, setLoreProgress] = useState(100);
  const [loreSecrets, setLoreSecrets] = useState(false);
  const [loreResult, setLoreResult] = useState<CanonLoreSearchResponse | null>(null);
  const [loreLoading, setLoreLoading] = useState(false);

  const loadEntries = async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await api.listWorldbook({
        save_id: currentSaveId,
        scope: currentSaveId ? scope : "global",
        layer: layerFilter === "all" ? undefined : layerFilter,
        era_scope: eraFilter === "all" ? undefined : eraFilter,
        q: searchQ.trim() || undefined,
      });
      setEntries(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "加载世界书失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open) {
      setNotice(null);
      setError(null);
      if (currentSave?.era) {
        setLoreEra(currentSave.era);
      }
      void loadEntries();
    }
  }, [open, scope, layerFilter, eraFilter, currentSaveId]);

  if (!open) return null;

  const openCreateForm = (prefill?: Partial<WorldbookEntryPayload>) => {
    const merged: WorldbookEntryPayload = {
      ...EMPTY_FORM,
      save_id: scope === "save_only" ? currentSaveId : null,
      era_scope: (currentSave?.era as WorldbookEraScope) ?? "all",
      ...prefill,
    };
    setEditingId(null);
    setForm(merged);
    setKeywordsText((merged.keywords ?? []).join("，"));
    setEditorOpen(true);
    setTab("entries");
  };

  const openEditForm = (item: WorldbookEntryItem) => {
    setEditingId(item.id);
    setForm({
      save_id: item.save_id,
      layer: item.layer,
      era_scope: (item.era_scope as WorldbookEraScope) || "all",
      era_visibility: item.era_visibility,
      title: item.title,
      keywords: item.keywords,
      content: item.content,
      enabled: item.enabled,
      priority: item.priority,
    });
    setKeywordsText(item.keywords.join("，"));
    setEditorOpen(true);
  };

  const handleSaveEntry = async () => {
    if (!form.title.trim() || !form.content.trim()) {
      setError("标题与内容不能为空");
      return;
    }
    const keywords = keywordsText
      .split(/[,，、;\n]+/)
      .map((s) => s.trim())
      .filter(Boolean);

    setLoading(true);
    setError(null);
    try {
      const payload: WorldbookEntryPayload = {
        ...form,
        title: form.title.trim(),
        content: form.content.trim(),
        keywords,
      };
      if (editingId !== null) {
        await api.updateWorldbookEntry(editingId, payload);
        setNotice(`已更新词条「${payload.title}」。`);
      } else {
        await api.createWorldbookEntry(payload);
        setNotice(`已创建词条「${payload.title}」。`);
      }
      setEditorOpen(false);
      await loadEntries();
    } catch (err) {
      setError(err instanceof Error ? err.message : "保存词条失败");
    } finally {
      setLoading(false);
    }
  };

  const handleToggleEnabled = async (item: WorldbookEntryItem) => {
    try {
      const updated = await api.updateWorldbookEntry(item.id, { enabled: !item.enabled });
      setEntries((prev) => prev.map((e) => (e.id === item.id ? updated : e)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "切换状态失败");
    }
  };

  const handleDeleteEntry = async (item: WorldbookEntryItem) => {
    try {
      await api.deleteWorldbookEntry(item.id);
      setEntries((prev) => prev.filter((e) => e.id !== item.id));
      setNotice(`已删除词条「${item.title}」。`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "删除失败");
    }
  };

  const handleExportJson = async () => {
    try {
      const data = await api.exportWorldbook(currentSaveId, currentSaveId ? scope : "global");
      const blob = new Blob([JSON.stringify(data.entries, null, 2)], {
        type: "application/json;charset=utf-8",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `douluo_worldbook_${scope}.json`;
      a.click();
      URL.revokeObjectURL(url);
      setNotice(`已导出 ${data.count} 条世界书词条。`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "导出失败");
    }
  };

  const handleImportJson = async () => {
    setError(null);
    setNotice(null);
    try {
      const parsed = JSON.parse(importJsonText) as unknown;
      const arr = Array.isArray(parsed)
        ? parsed
        : typeof parsed === "object" && parsed !== null && Array.isArray((parsed as { entries?: unknown[] }).entries)
          ? (parsed as { entries: unknown[] }).entries
          : null;
      if (!arr) {
        setError("JSON 需为词条数组 `[...]` 或包含 `entries` 数组的对象");
        return;
      }
      const res = await api.importWorldbook({
        save_id: importTargetSave ? currentSaveId : null,
        replace_existing: false,
        entries: arr as WorldbookEntryPayload[],
      });
      setNotice(`批量导入完成：新增 ${res.imported} 条，更新 ${res.updated} 条。`);
      setImportJsonText("");
      setTab("entries");
      await loadEntries();
    } catch (err) {
      setError(err instanceof Error ? `导入失败：${err.message}` : "JSON 解析失败");
    }
  };

  const handleReseed = async () => {
    setLoading(true);
    try {
      const res = await api.reseedWorldbook();
      setNotice(`已从内置斗罗骨架世界书补充/刷新 ${res.seeded} 条全局词条。`);
      await loadEntries();
    } catch (err) {
      setError(err instanceof Error ? err.message : "恢复默认世界书失败");
    } finally {
      setLoading(false);
    }
  };

  const handleLoreSearch = async () => {
    if (!loreQ.trim()) return;
    setLoreLoading(true);
    setError(null);
    try {
      const res = await api.searchCanonLore({
        q: loreQ.trim(),
        era: loreEra,
        max_progress: loreProgress,
        include_secrets: loreSecrets,
        limit: 6,
      });
      setLoreResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "原著知识库检索失败");
    } finally {
      setLoreLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <PixelBox variant="gold" className="w-full max-w-5xl max-h-[90vh] flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between border-b-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <h2 className="text-base font-bold text-px-gold tracking-wide">
            世界书
          </h2>
          <PixelButton size="sm" variant="ghost" onClick={onClose}>
            ✕
          </PixelButton>
        </div>

        {/* Navigation Tabs */}
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 border-b-2 border-px-border bg-px-bg">
          <div className="flex items-center gap-2">
            <PixelButton
              size="sm"
              variant={tab === "entries" ? "primary" : "secondary"}
              onClick={() => setTab("entries")}
            >
              世界书词条 ({entries.length})
            </PixelButton>
            <PixelButton
              size="sm"
              variant={tab === "lore_db" ? "primary" : "secondary"}
              onClick={() => setTab("lore_db")}
            >
              原著知识库检索 (1800万字)
            </PixelButton>
            <PixelButton
              size="sm"
              variant={tab === "import_export" ? "primary" : "secondary"}
              onClick={() => setTab("import_export")}
            >
              JSON 导入 / 导出
            </PixelButton>
          </div>
          {tab === "entries" && (
            <PixelButton size="sm" variant="primary" onClick={() => openCreateForm()}>
              + 新建词条
            </PixelButton>
          )}
        </div>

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
          {tab === "entries" && (
            <>
              {/* Filter Bar */}
              <div className="flex flex-wrap items-center gap-2">
                {currentSaveId && (
                  <select
                    value={scope}
                    onChange={(e) => setScope(e.target.value as "merged" | "global" | "save_only")}
                    className="pixel-input px-2 py-1 text-xs"
                  >
                    <option value="merged">合并视图（全局+当前存档）</option>
                    <option value="global">仅全局默认库</option>
                    <option value="save_only">仅当前存档专属</option>
                  </select>
                )}
                <select
                  value={layerFilter}
                  onChange={(e) => setLayerFilter(e.target.value)}
                  className="pixel-input px-2 py-1 text-xs"
                >
                  <option value="all">全部层级</option>
                  <option value="era">时代总纲 (era)</option>
                  <option value="universe">宇宙法则 (universe)</option>
                  <option value="dynamic">动态词条 (dynamic)</option>
                </select>
                <select
                  value={eraFilter}
                  onChange={(e) => setEraFilter(e.target.value)}
                  className="pixel-input px-2 py-1 text-xs"
                >
                  <option value="all">全部时代</option>
                  <option value="douluo_1">斗一</option>
                  <option value="douluo_2">斗二</option>
                  <option value="douluo_3">斗三</option>
                  <option value="douluo_4">斗四</option>
                  <option value="god_realm">神界/外传</option>
                </select>
                <input
                  type="text"
                  value={searchQ}
                  onChange={(e) => setSearchQ(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void loadEntries();
                  }}
                  placeholder="搜索标题 / 关键词 / 正文..."
                  className="pixel-input flex-1 min-w-[180px] px-2.5 py-1 text-xs"
                />
                <PixelButton size="sm" variant="secondary" onClick={() => void loadEntries()}>
                  筛选
                </PixelButton>
              </div>

              {/* Inline Create/Edit Form */}
              {editorOpen && (
                <PixelBox variant="gold" className="p-3.5 space-y-2.5 bg-px-panel-alt">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-bold text-px-gold">
                      {editingId !== null ? "编辑世界书词条" : "新建世界书词条"}
                    </span>
                    <PixelButton size="sm" variant="ghost" onClick={() => setEditorOpen(false)}>
                      取消
                    </PixelButton>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
                    <label className="block sm:col-span-2">
                      <span className="text-[11px] text-px-muted">词条标题</span>
                      <input
                        type="text"
                        value={form.title}
                        onChange={(e) => setForm((f) => ({ ...f, title: e.target.value }))}
                        className="pixel-input w-full mt-1 px-2 py-1 text-xs"
                      />
                    </label>
                    <label className="block">
                      <span className="text-[11px] text-px-muted">层级</span>
                      <select
                        value={form.layer}
                        onChange={(e) =>
                          setForm((f) => ({ ...f, layer: e.target.value as WorldbookLayer }))
                        }
                        className="pixel-input w-full mt-1 px-2 py-1 text-xs"
                      >
                        <option value="universe">宇宙法则 (universe)</option>
                        <option value="era">时代总纲 (era)</option>
                        <option value="dynamic">动态词条 (dynamic)</option>
                      </select>
                    </label>
                    <label className="block">
                      <span className="text-[11px] text-px-muted">适用时代</span>
                      <select
                        value={form.era_scope}
                        onChange={(e) =>
                          setForm((f) => ({ ...f, era_scope: e.target.value as WorldbookEraScope }))
                        }
                        className="pixel-input w-full mt-1 px-2 py-1 text-xs"
                      >
                        <option value="all">全时代通用</option>
                        <option value="douluo_1">斗一</option>
                        <option value="douluo_2">斗二</option>
                        <option value="douluo_3">斗三</option>
                        <option value="douluo_4">斗四</option>
                        <option value="god_realm">神界/外传</option>
                      </select>
                    </label>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
                    <label className="block sm:col-span-2">
                      <span className="text-[11px] text-px-muted">
                        触发关键词（逗号分隔，dynamic 层命中即注入）
                      </span>
                      <input
                        type="text"
                        value={keywordsText}
                        onChange={(e) => setKeywordsText(e.target.value)}
                        placeholder="如：星斗大森林，生命之湖，帝天"
                        className="pixel-input w-full mt-1 px-2 py-1 text-xs"
                      />
                    </label>
                    <label className="block">
                      <span className="text-[11px] text-px-muted">信息可见性</span>
                      <select
                        value={form.era_visibility}
                        onChange={(e) =>
                          setForm((f) => ({
                            ...f,
                            era_visibility: e.target.value as WorldbookVisibility,
                          }))
                        }
                        className="pixel-input w-full mt-1 px-2 py-1 text-xs"
                      >
                        <option value="public">公开常识</option>
                        <option value="hidden_in_d1_d2">斗一/斗二隐秘</option>
                        <option value="secret_truth">后台隐秘真相</option>
                      </select>
                    </label>
                    <label className="block">
                      <span className="text-[11px] text-px-muted">优先级（越小越靠前）</span>
                      <input
                        type="number"
                        value={form.priority}
                        onChange={(e) =>
                          setForm((f) => ({ ...f, priority: Number(e.target.value) || 100 }))
                        }
                        className="pixel-input w-full mt-1 px-2 py-1 text-xs"
                      />
                    </label>
                  </div>

                  {editingId === null && currentSaveId && (
                    <label className="inline-flex items-center gap-2 text-xs text-px-gold cursor-pointer">
                      <input
                        type="checkbox"
                        checked={form.save_id === currentSaveId}
                        onChange={(e) =>
                          setForm((f) => ({ ...f, save_id: e.target.checked ? currentSaveId : null }))
                        }
                        className="accent-px-gold"
                      />
                      仅限当前存档生效（不勾选则存入全局斗罗默认库）
                    </label>
                  )}

                  <label className="block">
                    <span className="text-[11px] text-px-muted">词条正文内容</span>
                    <textarea
                      rows={5}
                      value={form.content}
                      onChange={(e) => setForm((f) => ({ ...f, content: e.target.value }))}
                      className="pixel-input w-full mt-1 p-2 text-xs"
                    />
                  </label>

                  <div className="flex justify-end gap-2">
                    <PixelButton size="sm" variant="secondary" onClick={() => setEditorOpen(false)}>
                      取消
                    </PixelButton>
                    <PixelButton size="sm" variant="primary" disabled={loading} onClick={handleSaveEntry}>
                      保存词条
                    </PixelButton>
                  </div>
                </PixelBox>
              )}

              {/* Entries List */}
              <div className="space-y-2">
                {entries.map((item) => (
                  <PixelBox
                    key={item.id}
                    variant="subtle"
                    className={`p-3 space-y-1.5 ${!item.enabled ? "opacity-55" : ""}`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                        <input
                          type="checkbox"
                          checked={item.enabled}
                          onChange={() => void handleToggleEnabled(item)}
                          className="accent-px-gold"
                        />
                        <span className="px-1.5 py-0.5 text-[10px] bg-px-gold text-px-border font-bold">
                          {LAYER_LABEL[item.layer]}
                        </span>
                        <span className="px-1.5 py-0.5 text-[10px] bg-px-panel-alt border border-px-border text-px-text">
                          {ERA_LABEL[item.era_scope] ?? item.era_scope}
                        </span>
                        {item.save_id !== null && (
                          <span className="px-1.5 py-0.5 text-[10px] bg-px-accent/10 text-px-accent">
                            存档专属
                          </span>
                        )}
                        {item.era_visibility !== "public" && (
                          <span className="px-1.5 py-0.5 text-[10px] bg-px-accent/10 text-px-accent">
                            {VIS_LABEL[item.era_visibility]}
                          </span>
                        )}
                        <span className="text-sm font-bold text-px-text">{item.title}</span>
                        <span className="text-[10px] text-px-muted">P{item.priority}</span>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <PixelButton size="sm" variant="secondary" onClick={() => openEditForm(item)}>
                          编辑
                        </PixelButton>
                        <PixelButton
                          size="sm"
                          variant="danger"
                          onClick={() => void handleDeleteEntry(item)}
                        >
                          删除
                        </PixelButton>
                      </div>
                    </div>

                    {item.keywords.length > 0 && (
                      <div className="text-[11px] text-px-gold/90 pl-5">
                        关键词：{item.keywords.join(" · ")}
                      </div>
                    )}
                    <div className="text-xs text-px-muted pl-5 whitespace-pre-wrap line-clamp-3">
                      {item.content}
                    </div>
                  </PixelBox>
                ))}
                {!loading && entries.length === 0 && (
                  <div className="text-center py-8 text-xs text-px-muted">
                    未找到匹配的世界书词条。
                  </div>
                )}
              </div>
            </>
          )}

          {tab === "lore_db" && (
            <div className="space-y-3">
              <PixelBox variant="subtle" className="p-3 space-y-2.5">
                <div className="text-xs font-bold text-px-gold">
                  直连本地 7 部斗罗原著知识库（douluo_lore.db · 6,112 章 · 1,802 万字 FTS5 毫秒检索）
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="text"
                    value={loreQ}
                    onChange={(e) => setLoreQ(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") void handleLoreSearch();
                    }}
                    placeholder="输入人物 / 魂兽 / 地点 / 魂技名（如：冰碧帝皇蝎、八蛛矛、血神军团）..."
                    className="pixel-input flex-1 min-w-[220px] px-2.5 py-1.5 text-xs"
                  />
                  <select
                    value={loreEra}
                    onChange={(e) => setLoreEra(e.target.value)}
                    className="pixel-input px-2 py-1.5 text-xs"
                  >
                    <option value="all">全部时代</option>
                    <option value="douluo_1">斗一</option>
                    <option value="douluo_2">斗二</option>
                    <option value="douluo_3">斗三</option>
                    <option value="douluo_4">斗四</option>
                    <option value="god_realm">神界/外传</option>
                  </select>
                  <label className="flex items-center gap-1 text-xs text-px-muted">
                    防剧透进度≤
                    <input
                      type="number"
                      min={1}
                      max={100}
                      value={loreProgress}
                      onChange={(e) => setLoreProgress(Number(e.target.value) || 100)}
                      className="pixel-input w-14 px-1.5 py-1 text-xs"
                    />
                    %
                  </label>
                  <label className="inline-flex items-center gap-1 text-xs text-px-muted cursor-pointer">
                    <input
                      type="checkbox"
                      checked={loreSecrets}
                      onChange={(e) => setLoreSecrets(e.target.checked)}
                      className="accent-px-gold"
                    />
                    含隐秘真相
                  </label>
                  <PixelButton
                    size="sm"
                    variant="primary"
                    disabled={loreLoading}
                    onClick={() => void handleLoreSearch()}
                  >
                    {loreLoading ? "检索中..." : "检索原著库"}
                  </PixelButton>
                </div>
              </PixelBox>

              {loreResult && !loreResult.available && (
                <div className="text-xs text-px-gold">
                  未检测到 data/douluo_lore.db，请先运行 scripts/build_lore_db.py。
                </div>
              )}

              {loreResult && loreResult.available && (
                <div className="space-y-3">
                  {loreResult.entities.length > 0 && (
                    <div className="space-y-2">
                      <div className="text-xs font-bold text-px-gold">
                        命中结构化实体档案 ({loreResult.entities.length})
                      </div>
                      {loreResult.entities.map((ent) => (
                        <PixelBox key={ent.id} variant="subtle" className="p-3 space-y-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-sm font-bold text-px-text">
                              {ent.canonical_name}{" "}
                              <span className="text-xs text-px-muted font-normal">
                                ({ent.entity_type} · 原著提及 {ent.mention_count} 次)
                              </span>
                            </span>
                            <PixelButton
                              size="sm"
                              variant="secondary"
                              onClick={() =>
                                openCreateForm({
                                  title: `原著档案：${ent.canonical_name}`,
                                  keywords: [ent.canonical_name, ...ent.aliases.slice(0, 4)],
                                  content: [
                                    ent.faction ? `所属势力：${ent.faction}` : "",
                                    ent.power_profile ? `实力机制：${ent.power_profile}` : "",
                                    ent.personality_anchor ? `性格锚点：${ent.personality_anchor}` : "",
                                    ent.description,
                                  ]
                                    .filter(Boolean)
                                    .join("\n"),
                                })
                              }
                            >
                              + 转为世界书词条
                            </PixelButton>
                          </div>
                          <div className="text-xs text-px-muted">{ent.description}</div>
                        </PixelBox>
                      ))}
                    </div>
                  )}

                  <div className="space-y-2">
                    <div className="text-xs font-bold text-px-gold">
                      命中原著章节佐证片段 ({loreResult.passages.length})
                    </div>
                    {loreResult.passages.map((p) => (
                      <PixelBox key={p.chunk_id} variant="subtle" className="p-3 space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-bold text-px-gold">
                            《{p.book_title}》 {p.chapter_title}（进度 {p.progress_pct}%）
                          </span>
                          <PixelButton
                            size="sm"
                            variant="ghost"
                            onClick={() =>
                              openCreateForm({
                                title: `原著考据：${p.chapter_title}`,
                                keywords: p.mentioned_entities.slice(0, 5),
                                content: `出处：《${p.book_title}》${p.chapter_title}\n\n${p.text.slice(0, 600)}`,
                              })
                            }
                          >
                            + 引用为词条
                          </PixelButton>
                        </div>
                        <div className="text-xs text-px-text/90 whitespace-pre-wrap leading-relaxed">
                          {p.text.slice(0, 500)}
                          {p.text.length > 500 ? "..." : ""}
                        </div>
                      </PixelBox>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {tab === "import_export" && (
            <div className="space-y-3">
              <PixelBox variant="subtle" className="p-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-bold text-px-gold">导出当前世界书为 JSON</div>
                  <div className="text-xs text-px-muted mt-0.5">
                    用于备份或跨设备分享你的斗罗三层世界书
                  </div>
                </div>
                <div className="flex gap-2">
                  <PixelButton size="sm" variant="secondary" onClick={handleReseed} disabled={loading}>
                    刷新内置斗罗骨架库
                  </PixelButton>
                  <PixelButton size="sm" variant="primary" onClick={handleExportJson}>
                    导出 JSON 文件
                  </PixelButton>
                </div>
              </PixelBox>

              <PixelBox variant="subtle" className="p-4 space-y-2.5">
                <div className="text-sm font-bold text-px-gold">批量导入世界书 JSON</div>
                {currentSaveId && (
                  <label className="inline-flex items-center gap-2 text-xs text-px-text cursor-pointer">
                    <input
                      type="checkbox"
                      checked={importTargetSave}
                      onChange={(e) => setImportTargetSave(e.target.checked)}
                      className="accent-px-gold"
                    />
                    导入到当前存档专属库（不勾选则导入全局默认库，同标题自动更新）
                  </label>
                )}
                <textarea
                  rows={10}
                  value={importJsonText}
                  onChange={(e) => setImportJsonText(e.target.value)}
                  placeholder='粘贴世界书 JSON 数组，例如：[{"layer":"dynamic","era_scope":"douluo_2","title":"...","keywords":["..."],"content":"..."}]'
                  className="pixel-input w-full p-2.5 text-xs font-mono"
                />
                <div className="flex justify-end">
                  <PixelButton
                    variant="primary"
                    disabled={!importJsonText.trim() || loading}
                    onClick={handleImportJson}
                  >
                    执行批量导入
                  </PixelButton>
                </div>
              </PixelBox>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between border-t-2 border-px-border px-4 py-2.5 bg-px-panel-alt">
          <span className="text-xs text-px-muted">
            存档专属词条会覆盖同标题的全局词条；dynamic 层词条将在近 3 轮对话命中关键词时自动注入 L3
          </span>
          <PixelButton variant="secondary" onClick={onClose}>
            关闭
          </PixelButton>
        </div>
      </PixelBox>
    </div>
  );
}

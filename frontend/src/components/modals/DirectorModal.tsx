import { useEffect, useState } from "react";
import type {
  ArcBeatItem,
  ArcBeatStatus,
  WorldEventStatus,
  WorldTickResponse,
} from "../../api/client";
import { useGameStore } from "../../store/gameStore";
import { PixelBox } from "../pixel/PixelBox";
import { PixelButton } from "../pixel/PixelButton";

interface DirectorModalProps {
  open: boolean;
  onClose: () => void;
}

const EVENT_STATUS_META: Record<WorldEventStatus, { label: string; cls: string }> = {
  pending: { label: "待发生", cls: "bg-px-panel-alt text-px-muted border border-px-border" },
  canon: { label: "按原著", cls: "bg-px-ok/10 text-px-ok" },
  diverged: { label: "蝴蝶分歧", cls: "bg-px-gold/10 text-px-gold font-bold" },
  cancelled: { label: "已取消", cls: "bg-px-danger/10 text-px-danger" },
};

const BEAT_STATUS_LABEL: Record<ArcBeatStatus, string> = {
  todo: "待推进",
  active: "进行中",
  done: "已完成",
  revised: "蝴蝶改写",
};

const INTENSITY_OPTIONS: Array<{
  key: "strong" | "medium" | "sandbox";
  label: string;
  desc: string;
}> = [
  { key: "strong", label: "强干预", desc: "停滞 2 轮自动引入冲突推进节奏" },
  { key: "medium", label: "中度（默认）", desc: "停滞 3 轮或蝴蝶分歧时介入" },
  { key: "sandbox", label: "纯沙盒", desc: "关闭导演指令，仅保留活世界推演" },
];

export function DirectorModal({ open, onClose }: DirectorModalProps) {
  const {
    currentSaveId,
    directorState,
    isWorldTicking,
    isStreaming,
    isSettling,
    isPulsing,
    isRollingBack,
    refreshDirector,
    saveDirectorConfig,
    triggerWorldTick,
    revealForecast,
    revealButterfly,
    setDivineWatchEnabled,
    checkDivineWatch,
    consolidateDivineWatch,
    revealDivineWatchLog,
    deleteDivineWatchLog,
  } = useGameStore();

  const [tab, setTab] = useState<"director" | "events" | "butterflies" | "forecasts" | "divine_watch">("director");
  const [dwChecking, setDwChecking] = useState(false);
  const [dwConsolidating, setDwConsolidating] = useState(false);
  const [sessionRevealedDwIds, setSessionRevealedDwIds] = useState<Record<string, boolean>>({});
  const [eventTierFilter, setEventTierFilter] = useState<"all" | "major" | "minor" | "disrupted">("all");
  const [focusEvent, setFocusEvent] = useState<{id: number; title: string} | null>(null);
  useEffect(() => {
    setFocusEvent(null);
    setLastTick(null);
    setMajorNote("");
  }, [currentSaveId]);
  const [advanceDays, setAdvanceDays] = useState(7);
  const [activityDesc, setActivityDesc] = useState("闭关修炼与打探周边风声");
  const [majorNote, setMajorNote] = useState("");
  const [lastTick, setLastTick] = useState<WorldTickResponse | null>(null);

  // Editable outline draft
  const [playerGoal, setPlayerGoal] = useState("");
  const [arcTitle, setArcTitle] = useState("");
  const [arcBeats, setArcBeats] = useState<ArcBeatItem[]>([]);
  const [threadsText, setThreadsText] = useState("");
  const [directorCue, setDirectorCue] = useState("");
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    setSessionRevealedDwIds({});
    if (open && currentSaveId) {
      setNotice(null);
      void refreshDirector();
    }
  }, [open, currentSaveId, refreshDirector]);

  useEffect(() => {
    setSessionRevealedDwIds({});
  }, [tab]);

  useEffect(() => {
    if (directorState) {
      setPlayerGoal(directorState.outline.player_goal);
      setArcTitle(directorState.outline.current_arc_title);
      setArcBeats(directorState.outline.arc_beats.map((b) => ({ ...b })));
      setThreadsText(directorState.outline.long_term_threads.join("\n"));
      setDirectorCue(directorState.outline.last_director_cue);
    }
  }, [directorState]);

  if (!open) return null;

  const handleIntensityChange = async (intensity: "strong" | "medium" | "sandbox") => {
    await saveDirectorConfig({ director_intensity: intensity });
    setNotice(`导演强度已切换为「${INTENSITY_OPTIONS.find((x) => x.key === intensity)?.label}」。`);
  };

  const handleToggleFog = async () => {
    if (!directorState) return;
    const next = !directorState.fog_of_war;
    await saveDirectorConfig({ fog_of_war: next });
    setNotice(next ? "战争迷雾已开启：未获知真相与预告将保持遮罩防剧透。" : "已切换为上帝视角：完整展示所有幕后世界真相。");
  };

  const handleSaveOutline = async (regenerate = false) => {
    setSaving(true);
    setNotice(null);
    try {
      await saveDirectorConfig({
        player_goal: playerGoal,
        current_arc_title: arcTitle,
        arc_beats: arcBeats.filter((b) => b.beat.trim()),
        long_term_threads: threadsText
          .split("\n")
          .map((s) => s.trim())
          .filter(Boolean),
        last_director_cue: directorCue,
        regenerate_outline: regenerate,
      });
      setNotice(regenerate ? "已根据核心目标重新生成活大纲！" : "活大纲与导演设置已保存。");
    } finally {
      setSaving(false);
    }
  };

  const handleRunWorldTick = async () => {
    setNotice(null);
    const res = await triggerWorldTick({
      advance_days: advanceDays,
      focus_event_id: focusEvent?.id,
      activity_desc: activityDesc.trim() || "闭关修炼休整",
      major_event_note: majorNote.trim(),
      trigger_reason: majorNote.trim() ? "major_intervention" : "player_manual",
    });
    if (res) {
      setLastTick(res);
      setFocusEvent(null);
      setMajorNote("");
      setNotice(res.summary);
    }
  };

  const addBeat = () => {
    setArcBeats((prev) => [...prev, { beat: "", status: "todo" }]);
  };

  const updateBeat = (idx: number, patch: Partial<ArcBeatItem>) => {
    setArcBeats((prev) => prev.map((b, i) => (i === idx ? { ...b, ...patch } : b)));
  };

  const removeBeat = (idx: number) => {
    setArcBeats((prev) => prev.filter((_, i) => i !== idx));
  };

  const divergedCount =
    directorState?.world_events.filter((e) => e.status === "diverged").length ?? 0;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <PixelBox variant="gold" className="w-full max-w-5xl max-h-[90vh] flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between border-b-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <h2 className="text-base font-bold text-px-gold tracking-wide">
            活世界
          </h2>
          <PixelButton size="sm" variant="ghost" onClick={onClose}>
            ✕
          </PixelButton>
        </div>

        {/* Navigation + Fog Toggle */}
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 border-b-2 border-px-border bg-px-bg">
          <div className="flex flex-wrap items-center gap-1.5">
            <PixelButton
              size="sm"
              variant={tab === "director" ? "primary" : "secondary"}
              onClick={() => setTab("director")}
            >
              推演与活大纲
            </PixelButton>
            <PixelButton
              size="sm"
              variant={tab === "events" ? "primary" : "secondary"}
              onClick={() => setTab("events")}
            >
              原作节点账本 ({directorState?.world_events.length ?? 0}
              {divergedCount > 0 ? ` · 分歧${divergedCount}` : ""})
            </PixelButton>
            <PixelButton
              size="sm"
              variant={tab === "butterflies" ? "primary" : "secondary"}
              onClick={() => setTab("butterflies")}
            >
              蝴蝶真相 ({directorState?.butterfly_logs.length ?? 0})
            </PixelButton>
            <PixelButton
              size="sm"
              variant={tab === "forecasts" ? "primary" : "secondary"}
              onClick={() => setTab("forecasts")}
            >
              未来预告 ({directorState?.upcoming_forecasts.length ?? 0})
            </PixelButton>
            {directorState?.era === "douluo_2" && (
              <PixelButton
                size="sm"
                variant={tab === "divine_watch" ? "primary" : "secondary"}
                onClick={() => setTab("divine_watch")}
              >
                👁 神界注视 ({directorState.divine_watch?.enabled ? directorState.divine_watch.tier_label : "已关"})
              </PixelButton>
            )}
          </div>

          {directorState && (
            <PixelButton
              size="sm"
              variant={directorState.fog_of_war ? "secondary" : "primary"}
              onClick={() => void handleToggleFog()}
            >
              {directorState.fog_of_war ? "战争迷雾：开启" : "战争迷雾：关闭（上帝视角）"}
            </PixelButton>
          )}
        </div>

        {notice && (
          <div className="px-4 pt-2.5">
            <div className="px-3 py-2 text-xs bg-px-ok/10 border border-px-ok/40 text-px-ok">
              {notice}
            </div>
          </div>
        )}

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {!currentSaveId || !directorState ? (
            <div className="text-center py-8 text-xs text-px-muted">
              请先创建或选择一个存档以启用活世界与剧情导演。
            </div>
          ) : (
            <>
              {/* TAB 1: WORLD TICK + STORY DIRECTOR OUTLINE */}
              {tab === "director" && (
                <div className="space-y-4">
                  {/* Manual Time Advance / World Tick Card */}
                  <PixelBox variant="gold" className="p-3.5 space-y-3 bg-px-panel-alt/60">
                    <div className="flex items-center justify-between gap-2">
                      <div>
                        <div className="text-sm font-bold text-px-gold">
                          ⏳ 修炼 / 休整 / 推进时间（触发后台活世界推演）
                        </div>
                        <div className="text-[11px] text-px-muted mt-0.5">
                          当前日期：{directorState.current_date} · 推演将同步计算蝴蝶分歧、NPC 幕后动向、势力动态与防剧透未来预告
                        </div>
                      </div>
                    </div>

                    {focusEvent && (
                      <div className="text-xs text-px-gold flex flex-wrap justify-between gap-2">
                        <span>指定重推《{focusEvent.title}》 · 请在下方填写新前提，提交后写入分歧或取消结果。</span>
                        <button onClick={() => setFocusEvent(null)}>取消指定</button>
                      </div>
                    )}
                    <div className="grid grid-cols-1 sm:grid-cols-4 gap-2.5 text-xs">
                      <label className="block">
                        <span className="text-[11px] text-px-muted">推进天数</span>
                        <input
                          type="number"
                          min={0}
                          max={365}
                          value={advanceDays}
                          onChange={(e) => setAdvanceDays(Number(e.target.value) || 0)}
                          className="pixel-input w-full mt-1 px-2 py-1.5 text-xs"
                        />
                      </label>
                      <label className="block sm:col-span-3">
                        <span className="text-[11px] text-px-muted">主角期间行动（修炼/游历/闭关）</span>
                        <input
                          type="text"
                          value={activityDesc}
                          onChange={(e) => setActivityDesc(e.target.value)}
                          className="pixel-input w-full mt-1 px-2.5 py-1.5 text-xs"
                        />
                      </label>
                      <label className="block sm:col-span-4">
                        <span className="text-[11px] text-px-muted">
                          {focusEvent ? "新前提或替代走向（必填）" : "重大剧情干预备忘（可选）"}
                        </span>
                        <input
                          type="text"
                          value={majorNote}
                          onChange={(e) => setMajorNote(e.target.value)}
                          maxLength={500}
                          placeholder={focusEvent ? "写下有哪些条件已经改变" : "可填写已发生的关键干预"}
                          className="pixel-input w-full mt-1 px-2.5 py-1.5 text-xs"
                        />
                      </label>
                    </div>

                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] text-px-muted">
                        推演产生的世界事实默认每回合常驻
                      </span>
                      <PixelButton
                        variant="primary"
                        disabled={isWorldTicking || isStreaming || isSettling || isPulsing || isRollingBack || (!!focusEvent && !majorNote.trim())}
                        onClick={() => void handleRunWorldTick()}
                      >
                        {isWorldTicking ? "正在推演大陆风云..." : focusEvent ? "确认重推指定节点" : "⚡ 推进时间并触发世界推演"}
                      </PixelButton>
                    </div>

                    {lastTick && (
                      <div className="p-2.5 bg-px-bg border border-px-highlight text-xs space-y-1">
                        <div className="font-bold text-px-gold">
                          最新推演战报（{lastTick.new_date}）
                          {lastTick.used_fallback && (
                            <span className="ml-2 text-[10px] text-px-muted font-normal">
                              [本地因果规则推演]
                            </span>
                          )}
                        </div>
                        <div className="text-px-text whitespace-pre-wrap">{lastTick.summary}</div>
                        {lastTick.cultivation_report && (
                          <div className="p-1.5 bg-px-ok/10 border border-px-ok/40 text-[11px] text-px-ok">
                            ✦ {lastTick.cultivation_report}
                          </div>
                        )}
                        <div className="text-[11px] text-px-muted flex flex-wrap gap-3 pt-0.5">
                          <span>更新节点：{lastTick.updated_events.length}</span>
                          <span>新增蝴蝶真相：{lastTick.new_butterflies.length}</span>
                          <span>新增未来预告：{lastTick.new_forecasts.length}</span>
                          <span>NPC 幕后动向：{lastTick.npc_movement_count}</span>
                        </div>
                      </div>
                    )}
                  </PixelBox>

                  {/* Director Intensity Selector */}
                  <PixelBox variant="subtle" className="p-3 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-px-gold">幕后导演干预强度</span>
                      <span className="text-[11px] text-px-muted">
                        连续停滞计数：{directorState.outline.stagnation_counter} 轮
                      </span>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                      {INTENSITY_OPTIONS.map((opt) => {
                        const active = directorState.director_intensity === opt.key;
                        return (
                          <button
                            key={opt.key}
                            type="button"
                            onClick={() => void handleIntensityChange(opt.key)}
                            className={`text-left p-2.5 border-2 transition-colors ${
                              active
                                ? "border-px-gold bg-px-panel-alt text-px-text"
                                : "border-px-border bg-px-bg text-px-muted hover:border-px-highlight"
                            }`}
                          >
                            <div className="text-xs font-bold text-px-gold">{opt.label}</div>
                            <div className="text-[11px] mt-0.5">{opt.desc}</div>
                          </button>
                        );
                      })}
                    </div>
                  </PixelBox>

                  {/* Living Story Outline Editor */}
                  <PixelBox variant="subtle" className="p-3.5 space-y-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-bold text-px-gold">动态活大纲（可随时编辑）</span>
                      <div className="flex gap-2">
                        <PixelButton
                          size="sm"
                          variant="secondary"
                          disabled={saving}
                          onClick={() => void handleSaveOutline(true)}
                        >
                          按目标重构大纲
                        </PixelButton>
                        <PixelButton
                          size="sm"
                          variant="primary"
                          disabled={saving}
                          onClick={() => void handleSaveOutline(false)}
                        >
                          {saving ? "保存中..." : "保存大纲"}
                        </PixelButton>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      <label className="block">
                        <span className="text-[11px] text-px-muted">主角核心目标与期望基调</span>
                        <input
                          type="text"
                          value={playerGoal}
                          onChange={(e) => setPlayerGoal(e.target.value)}
                          placeholder="例如：在斗二时代截胡极北机缘、建立独立魂导势力..."
                          className="pixel-input w-full mt-1 px-2.5 py-1.5 text-xs"
                        />
                      </label>
                      <label className="block">
                        <span className="text-[11px] text-px-muted">当前篇章标题</span>
                        <input
                          type="text"
                          value={arcTitle}
                          onChange={(e) => setArcTitle(e.target.value)}
                          className="pixel-input w-full mt-1 px-2.5 py-1.5 text-xs"
                        />
                      </label>
                    </div>

                    <div className="space-y-1.5">
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] text-px-muted">阶段剧情节点（Arc Beats）</span>
                        <PixelButton size="sm" variant="ghost" onClick={addBeat}>
                          + 添加节点
                        </PixelButton>
                      </div>
                      {arcBeats.map((b, idx) => (
                        <div key={idx} className="flex items-center gap-1.5">
                          <select
                            value={b.status}
                            onChange={(e) =>
                              updateBeat(idx, { status: e.target.value as ArcBeatStatus })
                            }
                            className="pixel-input px-1.5 py-1 text-[11px] shrink-0"
                          >
                            {(Object.keys(BEAT_STATUS_LABEL) as ArcBeatStatus[]).map((st) => (
                              <option key={st} value={st}>
                                {BEAT_STATUS_LABEL[st]}
                              </option>
                            ))}
                          </select>
                          <input
                            type="text"
                            value={b.beat}
                            onChange={(e) => updateBeat(idx, { beat: e.target.value })}
                            className="pixel-input flex-1 px-2 py-1 text-xs"
                          />
                          <PixelButton size="sm" variant="danger" onClick={() => removeBeat(idx)}>
                            删
                          </PixelButton>
                        </div>
                      ))}
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                      <label className="block">
                        <span className="text-[11px] text-px-muted">长期暗线伏笔（每行一条）</span>
                        <textarea
                          rows={3}
                          value={threadsText}
                          onChange={(e) => setThreadsText(e.target.value)}
                          className="pixel-input w-full mt-1 p-2 text-xs"
                        />
                      </label>
                      <label className="block">
                        <span className="text-[11px] text-px-muted">
                          {directorState.director_intensity === "sandbox" ? "纯沙盒已停用导演指令" : "下一轮注入 L4 的隐形导演指令（消费一次后自动清空）"}
                        </span>
                        <textarea
                          rows={3}
                          disabled={directorState.director_intensity === "sandbox"}
                          value={directorCue}
                          onChange={(e) => setDirectorCue(e.target.value)}
                          placeholder="留空则由导演按停滞计数自动调度..."
                          className="pixel-input w-full mt-1 p-2 text-xs"
                        />
                      </label>
                    </div>
                  </PixelBox>
                </div>
              )}

              {/* TAB 2: CANON WORLD EVENTS LEDGER (Major + Minor) */}
              {tab === "events" && (
                <div className="space-y-2.5 text-xs">
                  <p className="text-px-muted leading-relaxed">直接前提已改变的节点可指定重推。间接受影响的节点会等待上游结果，已完成的历史保留原样。</p>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {(
                      [
                        ["disrupted", "待重推 (" + directorState.world_events.filter((e) => e.dependency_state === "disrupted").length + ")"],
                        ["all", `全部事件 (${directorState.world_events.length})`],
                        [
                          "major",
                          `关键大节点 (${directorState.world_events.filter((e) => (e.event_tier ?? "major") === "major").length})`,
                        ],
                        [
                          "minor",
                          `精细小事件 (${directorState.world_events.filter((e) => e.event_tier === "minor").length})`,
                        ],
                      ] as const
                    ).map(([k, label]) => (
                      <PixelButton
                        key={k}
                        size="sm"
                        variant={eventTierFilter === k ? "primary" : "secondary"}
                        onClick={() => setEventTierFilter(k)}
                      >
                        {label}
                      </PixelButton>
                    ))}
                  </div>
                  {directorState.world_events
                    .filter((ev) =>
                      eventTierFilter === "disrupted" ? ev.dependency_state === "disrupted" : eventTierFilter === "all"
                        ? true
                        : (ev.event_tier ?? "major") === eventTierFilter,
                    )
                    .map((ev) => {
                      const meta = EVENT_STATUS_META[ev.status];
                      const isMajor = (ev.event_tier ?? "major") === "major";
                      return (
                        <PixelBox
                          key={ev.id}
                          variant={ev.status === "diverged" ? "gold" : "subtle"}
                          className="p-3 space-y-1.5"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span
                                className={`px-1.5 py-0.5 text-[10px] font-bold ${
                                  isMajor
                                    ? "bg-px-gold text-px-border"
                                    : "bg-px-accent/10 text-px-accent border border-px-accent/40"
                                }`}
                              >
                                {isMajor ? "大节点" : "小事件"}
                              </span>
                              <span className={`px-1.5 py-0.5 text-[10px] ${meta.cls}`}>
                                {meta.label}
                              </span>
                              <span className="font-bold text-sm text-px-text">{ev.title}</span>
                            </div>
                            <span className="text-[11px] text-px-gold/90">
                              {ev.scheduled_time}
                              {ev.location ? ` · ${ev.location}` : ""}
                            </span>
                          </div>
                          {ev.key_actors.length > 0 && (
                            <div className="text-[11px] text-px-gold/90">
                              关键人物：{ev.key_actors.join(" · ")}
                            </div>
                          )}
                          {ev.dependencies.length > 0 && (
                            <div className="space-y-1 border-l-2 border-px-gold pl-2">
                              <div className="text-px-muted">关联节点 · {ev.dependencies.join(" / ")}</div>
                              {ev.dependency_reason && (
                                <div className={ev.dependency_state === "disrupted" ? "text-px-gold" : "text-px-muted"}>
                                  {ev.dependency_reason}
                                </div>
                              )}
                            </div>
                          )}
                          {ev.dependency_state === "disrupted" && (
                            <PixelButton size="sm" variant="secondary" onClick={() => {
                              setFocusEvent({id: ev.id, title: ev.title});
                              setAdvanceDays(0);
                              setMajorNote("");
                              setTab("director");
                            }}>指定此节点重推</PixelButton>
                          )}
                          {ev.prerequisites.length > 0 && (
                            <div className="text-[11px] text-px-muted">
                              前置依赖：{ev.prerequisites.join("；")}
                            </div>
                          )}
                          <div className="text-px-text/90">
                            <span className="text-px-muted">原著脉络：</span>
                            {ev.canon_outcome}
                          </div>
                          {ev.actual_outcome && (
                            <div className="p-2 bg-px-gold/10 border border-px-gold/40 text-px-gold">
                              <strong>实际演变：</strong>
                              {ev.actual_outcome}
                            </div>
                          )}
                        </PixelBox>
                      );
                    })}
                </div>
              )}

              {/* TAB 3: BUTTERFLY TRUTH LOGS */}
              {tab === "butterflies" && (
                <div className="space-y-2.5 text-xs">
                  {directorState.butterfly_logs.length === 0 ? (
                    <PixelBox variant="subtle" className="p-6 text-center text-px-muted">
                      当前尚未触发蝴蝶效应偏离。在「推演与活大纲」中输入重大干预并推进时间即可观测连锁真相。
                    </PixelBox>
                  ) : (
                    directorState.butterfly_logs.map((bf) => (
                      <PixelBox key={bf.id} variant="gold" className="p-3 space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-px-gold">
                            诱因（回合 #{bf.trigger_turn}）：{bf.cause}
                          </span>
                          {!bf.known_by_player && directorState.fog_of_war && (
                            <PixelButton
                              size="sm"
                              variant="secondary"
                              onClick={() => void revealButterfly(bf.id)}
                            >
                              揭晓世界真相
                            </PixelButton>
                          )}
                        </div>
                        {bf.rumor_in_transit && !bf.rumor_text && (
                          <div className="text-px-muted">风声还未传到当前地点。</div>
                        )}
                        {bf.rumor_text && (
                          <div className="text-px-text">
                            <span className="text-px-accent font-bold">江湖传闻：</span>
                            {bf.rumor_text}
                          </div>
                        )}
                        <div
                          className={`p-2 border ${
                            bf.known_by_player || !directorState.fog_of_war
                              ? "bg-px-bg border-px-gold/60 text-px-text"
                              : "bg-px-panel-alt border-px-border text-px-muted italic"
                          }`}
                        >
                          {bf.world_truth}
                        </div>
                      </PixelBox>
                    ))
                  )}
                </div>
              )}

              {/* TAB 4: PIXEL-MOSAIC SPOILER-GUARDED UPCOMING FORECASTS */}
              {tab === "forecasts" && (
                <div className="space-y-2.5 text-xs">
                  {directorState.upcoming_forecasts.length === 0 ? (
                    <PixelBox variant="subtle" className="p-6 text-center text-px-muted">
                      暂无未来事件预告（触发世界推演后将自动生成未来数周内的连锁变故预告）。
                    </PixelBox>
                  ) : (
                    directorState.upcoming_forecasts.map((fc) => {
                      const isMasked = !fc.revealed && directorState.fog_of_war;
                      return (
                        <PixelBox key={fc.id} variant="subtle" className="p-3 space-y-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-bold text-sm text-px-gold">{fc.title}</span>
                            <span className="text-[11px] text-px-muted">
                              {fc.expected_date} · {fc.location}
                            </span>
                          </div>
                          {isMasked ? (
                            <button
                              type="button"
                              onClick={() => void revealForecast(fc.id)}
                              className="w-full p-3 border-2 border-dashed border-px-highlight bg-px-panel-alt hover:border-px-gold text-center transition-colors"
                            >
                              查看剧透
                            </button>
                          ) : (
                            <div className="p-2.5 bg-px-bg border border-px-gold/50 text-px-text leading-relaxed">
                              {fc.spoiler_detail}
                            </div>
                          )}
                        </PixelBox>
                      );
                    })
                  )}
                </div>
              )}
              {/* TAB 5: DOULUO 2 TANG SAN DIVINE REALM SURVEILLANCE (Item 14) */}
              {tab === "divine_watch" && directorState.era === "douluo_2" && (
                <div className="space-y-3 text-xs">
                  <PixelBox variant="gold" className="p-3.5 space-y-3 bg-px-panel-alt text-px-text border-px-accent/40">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="text-sm font-bold text-px-accent">
                        👁 斗罗二 · 唐三神界监视
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <PixelButton
                          size="sm"
                          variant={directorState.divine_watch?.enabled ? "primary" : "secondary"}
                          onClick={() =>
                            void setDivineWatchEnabled(!(directorState.divine_watch?.enabled ?? true))
                          }
                        >
                          {directorState.divine_watch?.enabled ? "监视：开启" : "监视：已关闭"}
                        </PixelButton>
                        {directorState.divine_watch?.enabled && (
                          <>
                            <PixelButton
                              size="sm"
                              variant="secondary"
                              disabled={dwChecking || dwConsolidating}
                              onClick={async () => {
                                setDwChecking(true);
                                try {
                                  await checkDivineWatch();
                                  setNotice("👁 已完成神界巡视评估。");
                                } finally {
                                  setDwChecking(false);
                                }
                              }}
                            >
                              {dwChecking ? "巡视中..." : "⚡ 立即评估"}
                            </PixelButton>
                            {directorState.divine_watch.logs.length >= 2 && (
                              <PixelButton
                                size="sm"
                                variant="secondary"
                                disabled={dwChecking || dwConsolidating}
                                onClick={async () => {
                                  setDwConsolidating(true);
                                  try {
                                    await consolidateDivineWatch();
                                    setNotice("🗜 已将重复旧密录整合归档。");
                                  } finally {
                                    setDwConsolidating(false);
                                  }
                                }}
                              >
                                {dwConsolidating ? "整合中..." : "🗜 整合密录"}
                              </PixelButton>
                            )}
                          </>
                        )}
                      </div>
                    </div>

                    {directorState.divine_watch?.enabled && (
                      <>
                        {directorState.fog_of_war ? (
                          <div className="p-2.5 bg-px-panel-alt border border-px-accent/40 text-px-accent">
                            🌫 <strong>战争迷雾已开启</strong>：当前不直接暴露神界精确偏离数值与代理人名单（可关闭战争迷雾切换上帝视角，或点击下方单条密录手动揭晓）。
                            {directorState.divine_watch.shielded_by_truesight && (
                              <span className="ml-1.5 text-px-accent font-bold">
                                ✦ [真理洞悉联动] 你的真神残响正在微弱干扰并折散伪神窥探视线！
                              </span>
                            )}
                          </div>
                        ) : (
                          <div className="space-y-2">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-bold text-px-accent">
                                当前阶段：【{directorState.divine_watch.tier_label}】
                                {directorState.divine_watch.shielded_by_truesight && (
                                  <span className="ml-2 px-1.5 py-0.5 text-[10px] bg-px-accent/10 border border-px-accent/40 text-px-accent">
                                    ✦ 真理洞悉屏蔽生效（增速减半）
                                  </span>
                                )}
                              </span>
                              <span className="font-mono font-bold text-px-gold">
                                规划偏离度：{directorState.divine_watch.deviation_score} / 100
                              </span>
                            </div>
                            <div className="relative h-4 bg-px-panel-alt border border-px-accent/40">
                              <div
                                className="h-full bg-px-accent transition-all"
                                style={{ width: `${directorState.divine_watch.deviation_score}%` }}
                              />
                              <div className="absolute inset-y-0 left-[20%] w-px bg-white/30" />
                              <div className="absolute inset-y-0 left-[45%] w-px bg-px-gold" />
                              <div className="absolute inset-y-0 left-[70%] w-px bg-px-gold" />
                              <div className="absolute inset-y-0 left-[90%] w-px bg-px-danger" />
                            </div>
                            <div className="flex justify-between text-[10px] text-px-muted">
                              <span>0 静观</span>
                              <span>20 疑心</span>
                              <span>45 代理人</span>
                              <span>70 神谕压制</span>
                              <span>90 亲自下场</span>
                            </div>
                            {directorState.divine_watch.active_agents.length > 0 && (
                              <div className="text-[11px] text-px-text">
                                <span className="text-px-accent font-bold">活跃下界代理人/通道：</span>
                                {directorState.divine_watch.active_agents.join(" · ")}
                              </div>
                            )}
                          </div>
                        )}
                      </>
                    )}
                  </PixelBox>

                  {/* Divine Watch Observation Logs */}
                  {directorState.divine_watch?.enabled && (
                    <div className="space-y-2">
                      {directorState.divine_watch.logs.length === 0 ? (
                        <PixelBox variant="subtle" className="p-5 text-center text-px-muted">
                          神界暂未留存新的巡视记录（随时间推进、世界脉冲或重大蝴蝶分歧将定期触发唐三俯瞰评估）。
                        </PixelBox>
                      ) : (
                        directorState.divine_watch.logs.map((lg) => {
                          const isMasked = !sessionRevealedDwIds[lg.id];
                          return (
                            <PixelBox key={lg.id} variant="subtle" className="p-3 space-y-2">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex items-center gap-2">
                                  {lg.is_consolidated && (
                                    <span className="px-1.5 py-0.5 bg-px-gold/10 border border-px-gold/40 text-px-gold font-bold text-[10px]">
                                      ★ 阶段整合
                                    </span>
                                  )}
                                  <span className="px-1.5 py-0.5 bg-px-accent/10 border border-px-accent/40 text-px-accent font-bold text-[10px]">
                                    {isMasked ? "天外异兆 · 迷雾遮蔽" : `${lg.tier_label} (${lg.deviation_delta >= 0 ? "+" : ""}${lg.deviation_delta})`}
                                  </span>
                                  <span className="text-[11px] text-px-muted">
                                    {lg.date || "近期"} · {lg.turn_range ? `回合 ${lg.turn_range}` : `回合 #${lg.turn}`}
                                  </span>
                                </div>
                                <div className="flex items-center gap-1.5">
                                  {isMasked ? (
                                    <PixelButton
                                      size="sm"
                                      variant="secondary"
                                      onClick={async () => {
                                        if (!lg.revealed) {
                                          await revealDivineWatchLog(lg.id);
                                        }
                                        setSessionRevealedDwIds((prev) => ({ ...prev, [lg.id]: true }));
                                      }}
                                    >
                                      揭晓神界密录
                                    </PixelButton>
                                  ) : (
                                    <PixelButton
                                      size="sm"
                                      variant="ghost"
                                      onClick={() =>
                                        setSessionRevealedDwIds((prev) => {
                                          const next = { ...prev };
                                          delete next[lg.id];
                                          return next;
                                        })
                                      }
                                    >
                                      重归迷雾
                                    </PixelButton>
                                  )}
                                  <PixelButton
                                    size="sm"
                                    variant="ghost"
                                    title="删除此条神界密录并扣回对应偏离度"
                                    onClick={async () => {
                                      await deleteDivineWatchLog(lg.id);
                                      setNotice("已删除该条神界密录并同步调整偏离度。");
                                    }}
                                    className="text-px-muted hover:text-px-danger"
                                  >
                                    ✕
                                  </PixelButton>
                                </div>
                              </div>
                              {lg.player_omen && (
                                <div className="p-2 bg-px-bg border border-px-border text-px-text">
                                  <strong className="text-px-gold">下界直觉 / 异象：</strong>
                                  {lg.player_omen}
                                </div>
                              )}
                              {isMasked ? (
                                <div className="p-2.5 bg-px-panel-alt border border-dashed border-px-accent/40 text-px-muted text-[11px]">
                                  【迷雾遮蔽】神界云端之上的盘算与暗中干预已被隐藏（每次打开面板均默认重新归入迷雾，点击上方「揭晓神界密录」可临时查看）。
                                </div>
                              ) : (
                                <div className="space-y-1.5 p-2.5 bg-px-panel-alt border border-px-accent/40 text-px-text">
                                  <div>
                                    <strong className="text-px-accent">唐三神界盘算：</strong>
                                    {lg.tang_san_thought}
                                  </div>
                                  <div>
                                    <strong className="text-px-danger">实际干预动作：</strong>
                                    {lg.intervention_action}
                                  </div>
                                </div>
                              )}
                            </PixelBox>
                          );
                        })
                      )}
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between border-t-2 border-px-border px-4 py-2.5 bg-px-panel-alt">
          <span className="text-xs text-px-muted">
            NPC 幕后动向统一沉淀至 NPC 档案备注与势力动态，不另设独立预谋栏
          </span>
          <PixelButton variant="secondary" onClick={onClose}>
            关闭
          </PixelButton>
        </div>
      </PixelBox>
    </div>
  );
}

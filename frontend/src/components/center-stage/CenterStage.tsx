import { DiceBanner, RollReceipt } from "./RollReceipt";
import { Recap, FavoriteButton } from "./ReadingTools";
import { storyStyle } from "./storyStyle";
import { ERA_SHORT } from "../../era";
import { modelsReady } from "../modals/creator/localDraft";
import { ActionDock } from "./ActionDock";
import { useTurnReading } from "./useTurnReading";
import { Ink } from "../Ink";
import { lazy, Suspense, useEffect, useLayoutEffect, useImperativeHandle, useRef, useState } from "react";
import type { MessageItem } from "../../api/client";
import { useGameFields, useGameStore, useNarrationStore } from "../../store/gameStore";
import { PixelBox } from "../pixel/PixelBox";
import { PixelButton } from "../pixel/PixelButton";

const CritiqueModal = lazy(() => import("../modals/CritiqueModal").then((m) => ({ default: m.CritiqueModal })));

export interface Reader { jump:(id:number)=>void; loadEarlier:()=>void }

interface CenterStageProps {
  reader: React.Ref<Reader>;
  onScene: () => void;
  onOpenSaves: () => void;
  onOpenApiConfig: () => void;
}

interface CotStepSection {
  title: string;
  body: string;
}

function parseCotSteps(raw: string): CotStepSection[] {
  const normalized = (raw || "").trim();
  if (!normalized) return [];
  const matches = Array.from(normalized.matchAll(/^\s*\[step\s*\d+[^\]]*\]\s*$/gim));
  if (matches.length === 0) return [];
  const sections: CotStepSection[] = [];
  for (let i = 0; i < matches.length; i++) {
    const m = matches[i];
    const start = (m.index ?? 0) + m[0].length;
    const end = i + 1 < matches.length ? (matches[i + 1].index ?? normalized.length) : normalized.length;
    const title = m[0].trim().replace(/^\[|\]$/g, "");
    const body = normalized
      .slice(start, end)
      .replace(/^\s*-{3,}\s*$/gm, "")
      .trim();
    sections.push({ title, body });
  }
  return sections;
}

function TurnHeading({turn}: {turn:number}) {
  return <h3 className="turn-heading" tabIndex={-1}><span>第 {turn} 回合</span></h3>;
}

function StoryText({text,font}: {text:string; font:string}) {
  return <div className={"story-text whitespace-pre-wrap break-words text-px-text "+font}>
    {text.split(/\r?\n[ \t]*\r?\n+/).map((block,index)=><p key={index}>{block}</p>)}
  </div>;
}

function StreamingBubble({ storyFontClass }: { storyFontClass: string }) {
  const { streamingText, streamStatus, streamTurn } = useNarrationStore();
  const abortCurrentStream = useGameStore((s) => s.abortCurrentStream);
  const [streamElapsedSec, setStreamElapsedSec] = useState(0);
  useEffect(() => {
    const started = Date.now();
    const timer = window.setInterval(() => setStreamElapsedSec(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return (
    <div className="passage streaming">
      <div className="turn-bar" data-turn-start>
        <TurnHeading turn={streamTurn}/>
        <button type="button" className="stop-stream" onClick={abortCurrentStream}
          title="中止生成" aria-label="中止生成">
          <span>{streamElapsedSec}s</span> 停止
        </button>
      </div>
      {streamingText
        ? <StoryText text={streamingText} font={storyFontClass}/>
        : <p role="status" className="text-sm text-px-muted">{streamStatus || "正在连接模型接口…"}</p>}
    </div>
  );
}

export function CenterStage({ reader, onScene, onOpenSaves, onOpenApiConfig }: CenterStageProps) {
  const {
    saves,
    currentSaveId,
    messages,
    isStreaming,
    isSettling,
    isRollingBack,
    isPulsing,
    isLoading,
    isWorldTicking,
    danmakuLoadingIds,
    loadOlder, hasOlder, loadingOlder, hydrateLog,
    error,
    storyPixelFont,
    storyFontSize,
    generateOpening,
    editMessage,
    settleMessage,
    confirmState,
    generateDanmakuForMessage,
    rollbackToTurn,
    regenerateTurn,
    clearError, settleWarnings, clearWarnings,
  } = useGameFields(
    "saves", "currentSaveId", "messages", "isStreaming",
    "isSettling", "isRollingBack", "isPulsing", "isLoading", "isWorldTicking",
    "danmakuLoadingIds", "loadOlder", "hasOlder", "loadingOlder", "hydrateLog",
    "error", "storyPixelFont", "storyFontSize", "generateOpening",
    "editMessage", "settleMessage", "confirmState", "generateDanmakuForMessage", "rollbackToTurn",
    "regenerateTurn", "clearError", "settleWarnings", "clearWarnings",
  );

  const [expandedCot, setExpandedCot] = useState<Record<number, boolean>>({});
  const [collapsedDanmaku, setCollapsedDanmaku] = useState<Record<number, boolean>>({});
  const [critiqueTarget, setCritiqueTarget] = useState<MessageItem | null>(null);
  const [editingMsgId, setEditingMsgId] = useState<number | null>(null);
  const [editContentDraft, setEditContentDraft] = useState<string>("");
  const [editCotDraft, setEditCotDraft] = useState<string>("");
  const [editShowCot, setEditShowCot] = useState<boolean>(false);
  const [editSaving, setEditSaving] = useState<boolean>(false);
  const [editError, setEditError] = useState<string | null>(null);
  const lastId = messages[messages.length - 1]?.id;
  const {scrollRef, following, direction, showEnd, onScroll, jumpToStart, noteGesture} = useTurnReading(currentSaveId, lastId, isStreaming);
  const streamTurn = useNarrationStore(s=>s.streamTurn);
  const anchor = useRef<{ id: number; top: number } | null>(null);

  const currentSave = saves.find((s) => s.id === currentSaveId);
  const danmakuEnabled = currentSave?.enable_danmaku ?? true;
  const ready = useGameFields("profiles").profiles;
  const configured = modelsReady(ready);
  const busy = isStreaming || isRollingBack || isWorldTicking || isSettling || isLoading || isPulsing;
  const latestAssistant = [...messages].reverse().find((m) => m.role === "assistant");
  const unsettled = latestAssistant && latestAssistant.state_status !== "done";

  const latestTurn = isStreaming ? streamTurn : latestAssistant?.turn_index;

  useLayoutEffect(() => {
    anchor.current = null;
    setExpandedCot({});
    setEditingMsgId(null);
    setCritiqueTarget(null);
  }, [currentSaveId]);

  // Keep long, uninterrupted sessions bounded. Never discard an open editor or a reader's position.
  useEffect(() => {
    if (!lastId || lastId < 0 || !following.current || editingMsgId || loadingOlder || messages.length <= 64) return;
    useGameStore.setState((s) => s.messages === messages
      ? { messages: messages.slice(-64), hasOlder: true } : {});
  }, [lastId]);

  useLayoutEffect(() => {
    const el = scrollRef.current;
    if (!el || !anchor.current || loadingOlder) return;
    const previous = el.querySelector('[data-message="' + anchor.current.id + '"]');
    if (previous) el.scrollTop += previous.getBoundingClientRect().top - anchor.current.top;
    anchor.current = null;
  }, [messages[0]?.id, loadingOlder]);

  const prependHistory = () => {
    const first = scrollRef.current?.querySelector("[data-message]");
    if (first) anchor.current = { id: messages[0].id, top: first.getBoundingClientRect().top };
    void loadOlder();
  };

  const openMessageEditor = async (item: MessageItem) => {
    const msg = await hydrateLog(item);
    if (!msg) return;
    setEditingMsgId(msg.id);
    setEditContentDraft(msg.content);
    setEditCotDraft(msg.cot_log || "");
    setEditShowCot(false);
    setEditError(null);
  };

  const cancelMessageEditor = () => {
    setEditingMsgId(null);
    setEditError(null);
  };

  const handleStripTurnCheckInDraft = () => {
    const re = /(?:```[a-zA-Z]*\s*)?<\s*turn[_-]?check\s*>([\s\S]*?)<\/\s*turn[_-]?check\s*>(?:\s*```)?/gi;
    const found: string[] = [];
    const cleaned = editContentDraft
      .replace(re, (_m, inner: string) => {
        const trimmed = (inner || "").trim();
        if (trimmed) found.push(trimmed);
        return "";
      })
      .replace(/<\/?article>/gi, "")
      .replace(/\n{3,}/g, "\n\n")
      .trim();
    setEditContentDraft(cleaned);
    if (found.length > 0) {
      const mergedCot = [editCotDraft.trim(), ...found].filter(Boolean).join("\n\n");
      setEditCotDraft(mergedCot);
      setEditShowCot(true);
    }
  };

  const handleSaveEditedMessage = async (msg: MessageItem) => {
    const trimmed = editContentDraft.trim();
    if (!trimmed) {
      setEditError("正文内容不能为空");
      return;
    }
    setEditSaving(true);
    setEditError(null);
    try {
      await editMessage(msg.id, trimmed, msg.role === "assistant" ? editCotDraft : undefined);
      setEditingMsgId(null);
    } catch (err) {
      setEditError(err instanceof Error ? err.message : "保存修改失败");
    } finally {
      setEditSaving(false);
    }
  };

  const handleRollbackClick = async (turnIndex: number) => {
    const latestTurn = currentSave?.current_turn ?? 0;
    const confirmed =
      turnIndex >= latestTurn ||
      window.confirm(
        `确认 SL 回溯至第 #${turnIndex} 回合结束状态？第 #${turnIndex + 1} 回合及之后的剧情、状态变化与往事记录将被清除并无损还原。`,
      );
    if (!confirmed) return;
    await rollbackToTurn(turnIndex);
  };

  const handleRegenerateClick = async (turnIndex: number) => {
    const latestTurn = currentSave?.current_turn ?? 0;
    if (turnIndex < latestTurn) {
      const ok = window.confirm(
        `重新生成第 #${turnIndex} 回合成功后将移除第 #${turnIndex + 1} 回合及之后的内容，确认继续？`,
      );
      if (!ok) return;
    }
    await regenerateTurn(turnIndex);
  };

  const storyFontClass = storyStyle(storyPixelFont,storyFontSize);
  useImperativeHandle(reader,()=> ({loadEarlier:prependHistory,jump:(id:number)=>{
    const el=scrollRef.current;
    const target=el?.querySelector<HTMLElement>('[data-message="'+id+'"] .turn-heading');
    if (!el || !target) return;
    following.current=false;
    el.scrollTop+=target.getBoundingClientRect().top-el.getBoundingClientRect().top-12;
    target.focus({preventScroll:true});
  }}));

  return (
    <main className="page">
      {currentSave && <button className="frontispiece" onClick={onScene} title="查看场景与任务">
        <span className="place"><Ink name="pin"/><b>{currentSave.current_location || currentSave.name}</b></span>
        <span className="weather">
          <Ink name="sun"/><span>{[ERA_SHORT[currentSave.era],currentSave.current_date.replace(/^斗罗历/,""),currentSave.time_of_day,currentSave.weather].filter(Boolean).join(" · ")}</span>
        </span>
      </button>}
      {currentSave && !busy && !unsettled && <Recap key={currentSave.id} save={currentSave}/>}
      {settleWarnings.length>0 && <div className="notice">
        <details><summary>{settleWarnings[0]} {settleWarnings.length>1 && "（共 "+settleWarnings.length+" 条）"}</summary>
          {settleWarnings.map((w,i)=><p key={i}>{w}</p>)}
        </details>
        <button aria-label="清除提示" onClick={clearWarnings}><Ink name="x"/></button>
      </div>}
      {error && (
        <div className="mx-4 mt-3 px-3.5 py-2.5 bg-px-danger/15 border-2 border-px-danger flex items-center justify-between gap-3 text-sm text-px-text font-bold">
          <span>⚠ {error}</span>
          {!configured && <button className="shrink-0 underline" onClick={onOpenApiConfig}>配置模型</button>}
          <PixelButton size="sm" variant="ghost" onClick={clearError}>
            关闭
          </PixelButton>
        </div>
      )}

      {currentSave?.pending_critique_directive && (
        <div className="mx-4 mt-2.5 px-3 py-1.5 bg-px-panel-alt border border-px-gold/70 text-xs text-px-gold flex items-center justify-between gap-2">
          <span className="truncate">
            ✏ 待生效纠偏：{currentSave.pending_critique_directive}
          </span>
        </div>
      )}

      <div ref={scrollRef} onScroll={onScroll} tabIndex={0} aria-label="正文"
        onWheel={noteGesture} onTouchMove={noteGesture}
        onPointerDown={e=>{if(e.target===e.currentTarget) noteGesture()}}
        onKeyDown={e=>{if(["PageDown","PageUp","ArrowUp","ArrowDown","Home","End"," "].includes(e.key)) noteGesture()}}
        className="story-pages">
        {isLoading && !messages.length ? <div className="text-center text-px-muted" role="status">正在翻开手记…</div> : !currentSaveId ? (
          <section className="start">
            <div className="landscape"><h2>斗罗手记</h2></div>
            <div>
              <button className="write" onClick={onOpenSaves}><Ink name="feather"/>{saves.length?"打开存档":"新建冒险"}</button>
              <button onClick={onOpenApiConfig}><Ink name="settings"/>配置模型</button>
            </div>
          </section>
        ) : messages.length === 0 && !isStreaming ? (
          <div className="pt-4">
            <div className="space-y-4">
              {currentSave?.opening_pitch ? (
                <div className="bg-px-panel/80 border-2 border-px-border p-3.5 space-y-1.5">
                  <div className="text-xs font-bold text-px-gold">序章</div>
                  <div className="text-sm text-px-text leading-relaxed whitespace-pre-wrap">
                    {currentSave.opening_pitch}
                  </div>
                </div>
              ) : (
                null
              )}

              {!configured && <div className="text-center space-y-3">
                <p>角色已保存。填写默认模型后，即可生成第一回合。</p>
                <PixelButton onClick={onOpenApiConfig}>配置模型</PixelButton>
              </div>}
              <div className="flex justify-center pt-1">
                <PixelButton
                  variant="primary"
                  disabled={busy || !configured}
                  onClick={() => void generateOpening(currentSave?.opening_pitch || "")}
                >
                  展开序幕
                </PixelButton>
              </div>
            </div>
          </div>
        ) : (
          <>
            {hasOlder && (
              <div className="text-center">
                <PixelButton size="sm" variant="secondary" disabled={loadingOlder || isLoading || isRollingBack}
                  onClick={prependHistory}>
                  {loadingOlder ? "读取中…" : "↑ 加载更早的对话"}
                </PixelButton>
              </div>
            )}
            {messages.map((msg) => {
              const isUser = msg.role === "user";
              const cotVisible = !!expandedCot[msg.id];
              const dmHidden = !!collapsedDanmaku[msg.id];
              const dmLoading = !!danmakuLoadingIds[msg.id];
              const isLatestTurn = msg.turn_index === (currentSave?.current_turn ?? 0);

              return (
                <div
                  key={msg.id} data-message={msg.id}
                  className={`flex ${isUser ? "justify-end" : "justify-start"}`}
                >
                  <PixelBox
                    variant={isUser ? "subtle" : "story"}
                    className={isUser ? "passage action" : "passage"}
                  >
                    <div className="turn-bar" data-turn-start={!isStreaming && msg === latestAssistant ? true : undefined}>
                      {isUser ? <span>你</span> : <TurnHeading turn={msg.turn_index}/>}
                      <details className="turn-actions">
                        <summary aria-label={"第 "+msg.turn_index+" 回合"+(isUser?"行动":"正文")+"操作"}>•••</summary>
                        <div onClick={e=>{if((e.target as Element).closest("button")) e.currentTarget.closest("details")?.removeAttribute("open")}}>
                        {!isUser && !!(msg.cot_length || msg.cot_log) && (
                          <button
                            type="button"
                            onClick={async () => {
                              if (cotVisible || await hydrateLog(msg)) {
                                setExpandedCot((prev) => ({ ...prev, [msg.id]: !prev[msg.id] }));
                              }
                            }}
                            className="px-2 py-0.5 text-[11px] border border-px-highlight text-px-muted hover:text-px-gold"
                          >
                            {cotVisible
                              ? `隐藏思维链 (${msg.cot_length ?? msg.cot_log.length}字)`
                              : `查看思维链 (${msg.cot_length ?? msg.cot_log.length}字)`}
                          </button>
                        )}
                        {msg.id > 0 && (
                          <button
                            type="button"
                            disabled={busy}
                            title="直接查看或手动编辑该条对话文本（保存后立即影响后续回合上下文）"
                            onClick={() =>
                              editingMsgId === msg.id ? cancelMessageEditor() : openMessageEditor(msg)
                            }
                            className={`px-2 py-0.5 text-[11px] border font-bold disabled:opacity-40 ${
                              editingMsgId === msg.id
                                ? "border-px-accent bg-px-accent text-white"
                                : "border-px-highlight text-px-muted hover:text-px-accent"
                            }`}
                          >
                            {editingMsgId === msg.id ? "收起编辑" : "编辑"}
                          </button>
                        )}
                        {!isUser && (
                          <>
                            <button
                              type="button"
                              disabled={busy}
                              title="向 AI 评价哪里不合理，自动修正正文、记忆与当前存档世界书"
                              onClick={() => setCritiqueTarget(msg)}
                              className="px-2 py-0.5 text-[11px] border border-px-gold/70 text-px-gold hover:bg-px-gold/15 font-bold disabled:opacity-40"
                            >
                              评价与纠偏
                            </button>
                            {msg.can_rewrite && (
                              <button
                                type="button"
                                disabled={busy}
                                title="回溯到本回合前并重新生成"
                                onClick={() => void handleRegenerateClick(msg.turn_index)}
                                className="px-2 py-0.5 text-[11px] border border-px-highlight text-px-muted hover:text-px-gold disabled:opacity-40"
                              >
                                重新生成
                              </button>
                            )}
                            {!isLatestTurn && msg.has_snapshot !== false && (
                              <button
                                type="button"
                                disabled={busy}
                                title="无损状态快照 SL 回溯到此回合（保留最近 15 回合）"
                                onClick={() => void handleRollbackClick(msg.turn_index)}
                                className="px-2 py-0.5 text-[11px] border border-px-highlight text-px-muted hover:text-px-gold disabled:opacity-40"
                              >
                                回溯至此
                              </button>
                            )}
                            {danmakuEnabled && !msg.danmaku && !dmLoading && (
                              <button
                                type="button"
                                title="为此回合生成弹幕"
                                onClick={() => void generateDanmakuForMessage(msg.id)}
                                className="px-2 py-0.5 text-[11px] border border-px-highlight text-px-muted hover:text-px-accent"
                              >
                                弹幕
                              </button>
                            )}
                          </>
                        )}
                        </div>
                      </details>
                    </div>
                    {!isUser && isLatestTurn && msg.state_status!=="done" && <div className="flex flex-wrap gap-2 mb-2" role="status">
                        {msg.state_status === "failed" && (
                          <PixelButton
                            size="sm"
                            variant="danger"
                            disabled={busy}
                            onClick={() => void settleMessage(msg.id)}
                          >
                            {isSettling ? "重算中..." : "重算状态"}
                          </PixelButton>
                        )}
                        {msg.state_status === "pending" && !busy && (
                          <PixelButton
                            size="sm"
                            variant="secondary"
                            onClick={() => void settleMessage(msg.id)}
                          >
                            触发结算
                          </PixelButton>
                        )}
                        {!busy && (
                          <PixelButton
                            size="sm"
                            variant="ghost"
                            onClick={() => {
                              if (window.confirm("确认采用当前面板数值并跳过 AI 结算？可先用 GM 编辑修正数值。确认后本回合将不能再自动结算。")) {
                                void confirmState(msg.id);
                              }
                            }}
                          >
                            手动确认状态
                          </PixelButton>
                        )}
                    </div>}

                    {!isUser && cotVisible && msg.cot_log && (() => {
                      const steps = parseCotSteps(msg.cot_log);
                      if (steps.length > 0) {
                        return (
                          <div className="mb-3 max-h-[420px] overflow-y-auto p-2.5 bg-px-bg border border-px-highlight space-y-2 text-xs">
                            <div className="flex items-center justify-between text-[11px] text-px-muted border-b border-px-border/70 pb-1">
                              <span className="font-bold text-px-gold">🧠 思维链推演（{steps.length} 步 · {msg.cot_log.length} 字）</span>
                            </div>
                            {steps.map((sec, idx) => (
                              <div
                                key={`${msg.id}-step-${idx}`}
                                className="border-l-2 border-px-gold/80 bg-px-panel-alt/50 px-2.5 py-2 space-y-1"
                              >
                                <div className="font-bold text-px-gold text-[11px] tracking-wide">
                                  {sec.title}
                                </div>
                                <div className="text-px-text/90 whitespace-pre-wrap leading-relaxed font-mono text-[11px]">
                                  {sec.body}
                                </div>
                              </div>
                            ))}
                          </div>
                        );
                      }
                      return (
                        <div className="mb-3 max-h-[360px] overflow-y-auto p-2.5 bg-px-bg border border-px-highlight text-xs text-px-muted whitespace-pre-wrap font-mono leading-relaxed">
                          {msg.cot_log}
                        </div>
                      );
                    })()}

                    {editingMsgId === msg.id ? (
                      <div className="space-y-2.5">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                          <span className="font-bold text-px-accent">
                            编辑「{isUser ? "玩家行动" : "叙事正文"}」（{editContentDraft.length} 字）
                          </span>
                          <div className="flex flex-wrap items-center gap-1.5">
                            {!isUser && /<\s*turn[_-]?check\s*>/i.test(editContentDraft) && (
                              <button
                                type="button"
                                onClick={handleStripTurnCheckInDraft}
                                className="px-2 py-0.5 text-[11px] font-bold border border-px-gold bg-px-panel-alt text-px-gold hover:bg-px-gold hover:text-px-border"
                                title="自动剥离正文中误露出的 <turn_check>...</turn_check> 块并移入隐藏自检日志"
                              >
                                🧹 一键剥离 &lt;turn_check&gt;
                              </button>
                            )}
                            {!isUser && (
                              <button
                                type="button"
                                onClick={() => setEditShowCot((v) => !v)}
                                className="px-2 py-0.5 text-[11px] border border-px-highlight text-px-muted hover:text-px-text"
                              >
                                {editShowCot ? "收起隐藏自检日志" : "查看/编辑 <turn_check> 日志"}
                              </button>
                            )}
                          </div>
                        </div>

                        <textarea
                          rows={isUser ? 4 : 12}
                          value={editContentDraft}
                          onChange={(e) => setEditContentDraft(e.target.value)}
                          className={`pixel-input w-full p-2.5 leading-relaxed resize-y ${storyFontClass}`}
                        />

                        {!isUser && editShowCot && (
                          <div className="space-y-1">
                            <div className="text-[11px] font-bold text-px-muted">
                              隐藏自检日志（cot_log）：
                            </div>
                            <textarea
                              rows={6}
                              value={editCotDraft}
                              onChange={(e) => setEditCotDraft(e.target.value)}
                              className="pixel-input w-full p-2 text-xs font-mono leading-relaxed resize-y"
                            />
                          </div>
                        )}

                        {editError && (
                          <div className="text-xs text-px-danger font-bold">⚠ {editError}</div>
                        )}

                        <div className="flex items-center justify-end gap-2">
                          <PixelButton
                            type="button"
                            size="sm"
                            variant="ghost"
                            disabled={editSaving}
                            onClick={cancelMessageEditor}
                          >
                            取消
                          </PixelButton>
                          <PixelButton
                            type="button"
                            size="sm"
                            variant="primary"
                            disabled={editSaving}
                            onClick={() => void handleSaveEditedMessage(msg)}
                          >
                            {editSaving ? "保存中..." : "💾 保存修改"}
                          </PixelButton>
                        </div>
                      </div>
                    ) : (
                      <>
                        {!isUser && msg.journal?.[0] && <DiceBanner line={msg.journal[0]}/>}
                        <StoryText text={msg.content} font={storyFontClass}/>
                      </>
                    )}

                    {!isUser && !!msg.journal?.length && <RollReceipt lines={msg.journal}/>}

                    {!isUser && msg.id>0 && <FavoriteButton msg={msg}/>}

                    {/* Optional turn comments */}
                    {!isUser && danmakuEnabled && (dmLoading || msg.danmaku) && (
                      <div className="mt-3.5 marginalia-box">
                        <div className="px-3 py-1.5 marginalia-header border-b border-px-border flex items-center justify-between gap-2 text-xs">
                          <div className="flex items-center gap-2 min-w-0">
                            <Ink name="chat"/>
                            <span className="font-bold text-px-gold truncate">
                              {msg.danmaku?.room_title ?? "弹幕加载中..."}
                            </span>
                            {msg.danmaku?.highlight_tag && (
                              <span className="px-1.5 py-0.5 bg-px-panel-alt text-px-gold font-bold text-[11px] shrink-0">
                                {msg.danmaku.highlight_tag}
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-2 shrink-0">
                            {!dmLoading && (
                              <button
                                type="button"
                                onClick={() => void generateDanmakuForMessage(msg.id)}
                                className="text-xs text-px-gold hover:text-px-gold"
                              >
                                换一批
                              </button>
                            )}
                            <button
                              type="button"
                              onClick={() =>
                                setCollapsedDanmaku((prev) => ({
                                  ...prev,
                                  [msg.id]: !prev[msg.id],
                                }))
                              }
                              className="text-xs text-px-gold hover:text-px-text"
                            >
                              {dmHidden ? "展开" : "收起"}
                            </button>
                          </div>
                        </div>

                        {!dmHidden && (
                          <div className="p-2.5 space-y-1.5 text-xs">
                            {dmLoading ? (
                              <div className="text-xs text-px-gold animate-pulse">
                                ● 正在接收弹幕信号...
                              </div>
                            ) : (
                              msg.danmaku?.comments.map((c, idx) => (
                                <div key={idx} className="leading-snug flex items-baseline gap-1.5">
                                  <span className="text-[11px] text-px-gold shrink-0">
                                    [{c.user}]
                                  </span>
                                  <span style={{ color: c.color ? "color-mix(in srgb, currentColor 78%, "+c.color+")" : undefined }}>{c.text}</span>
                                </div>
                              ))
                            )}
                          </div>
                        )}
                      </div>
                    )}
                  </PixelBox>
                </div>
              );
            })}

            {isStreaming && (
              <StreamingBubble storyFontClass={storyFontClass} />
            )}
          </>
        )}
      </div>
      {direction && latestTurn != null && (
        <nav className="turn-jump" aria-label="正文定位">
          <button type="button" onClick={jumpToStart}>
            {direction==="up" ? "↑" : "↓"} 第 {latestTurn} 回合开头
          </button>
          {showEnd && <button type="button" onClick={()=>{
            const page=scrollRef.current;
            if (page) {following.current=false;page.scrollTop=page.scrollHeight;}
          }}>↓ 末尾</button>}
        </nav>
      )}

      {currentSaveId && <ActionDock key={currentSaveId} choices={latestAssistant?.choices ?? []}
        blocked={busy || !!unsettled}/>}

      {critiqueTarget && (
        <Suspense fallback={<div role="status">正在打开评价…</div>}>
          <CritiqueModal open message={critiqueTarget} onClose={() => setCritiqueTarget(null)} />
        </Suspense>
      )}
    </main>
  );
}

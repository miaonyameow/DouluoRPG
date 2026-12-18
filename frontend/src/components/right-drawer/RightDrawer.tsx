import { TurnIndex } from "./TurnIndex";
import { Traveler } from "../left-panel/Traveler";
import { usePreference } from "../Journal";
import { Ink } from "../Ink";
import mapArt from "../../art/map.png";
import { useRef, useState, useLayoutEffect } from "react";
import { Chronicle } from "./Chronicle";
import type { NpcItem, RumorItem } from "../../api/client";
import { useGameFields, useGameStore } from "../../store/gameStore";
import { NpcDetailModal } from "../modals/NpcDetailModal";
import { PixelBox } from "../pixel/PixelBox";
import { PixelButton } from "../pixel/PixelButton";

const pages=[
  ["overview","总览","compass"],["scene","行程","flag"],["inventory","行囊","bag"],
  ["npcs","人物","users"],["memories","往事","moon"],["gazette","见闻","feather"],
] as const;
export type DrawerTab = typeof pages[number][0] | "archive" | "contents";
const titles:Record<DrawerTab,string>={
  overview:"行旅手札",scene:"场景与任务",inventory:"行囊",npcs:"人物志",memories:"往事",
  gazette:"大陆见闻",archive:"角色档案",contents:"回合目录",
};
interface RightDrawerProps {
  visible:boolean;
  floating:boolean;
  tab:DrawerTab;
  show:(tab:DrawerTab)=>void;
  closeSide: () => void;
  onOpenDirector: () => void;
  onJump:(id:number)=>void;
  onEarlier:()=>void;
}

const RUMOR_CAT_META: Record<RumorItem["category"], { label: string; cls: string }> = {
  headline: { label: "大陆头条", cls: "bg-px-danger text-white" },
  rumor: { label: "江湖流言", cls: "bg-px-gold/10 text-px-gold" },
  gossip: { label: "酒馆八卦", cls: "bg-px-ok text-white" },
};


export function RightDrawer({ visible, floating, tab, show, onJump, onEarlier, closeSide, onOpenDirector }: RightDrawerProps) {
  const {
    saves,
    currentSaveId,
    character,
    npcs,
    directorState,
    isPulsing,
    revealForecast,
    toggleNpcFavorite,
    removeQuest,
    markRumorsRead,
    triggerWorldPulse,
  } = useGameFields(
    "saves", "currentSaveId", "character", "npcs",
    "directorState", "isPulsing",
    "revealForecast", "toggleNpcFavorite", "removeQuest", "markRumorsRead",
    "triggerWorldPulse",
  );

  function planTravel(name:string) {
    const {draftInput,setDraftInput}=useGameStore.getState();
    setDraftInput([draftInput.trimEnd(),"前往"+name].filter(Boolean).join("，"));
    closeSide();
    requestAnimationFrame(()=>document.querySelector<HTMLTextAreaElement>(".composer textarea")?.focus());
  }

  const body=useRef<HTMLDivElement>(null);
  useLayoutEffect(()=>{if(body.current) body.current.scrollTop=0},[tab]);
  const [people,setPeople]=useState("");
  const [selectedNpc, setSelectedNpc] = useState<NpcItem | null>(null);
  const [gazetteModalOpen, setGazetteModalOpen] = useState(false);


  const currentSave = saves.find((s) => s.id === currentSaveId);

  const [tracking, track] = usePreference("journal.quest."+currentSaveId);

  const inv = character?.categorized_inventory;
  const knownNpcs = npcs.filter(n=>n.known_by_player && [n.name,n.identity,n.relationship].join(" ").toLowerCase().includes(people.trim().toLowerCase()));
  const favoriteNpcs = npcs.filter((n) => n.is_favorite && n.life_status !== "dead");
  const activeQuests = (currentSave?.quests ?? []).filter((q) => q.status === "active");
  const mainQuests = activeQuests.filter((q) => q.type === "main");
  const sideQuests = activeQuests.filter((q) => q.type !== "main");
  const nearbyLocations = currentSave?.nearby_locations ?? [];
  const rumors = currentSave?.rumors ?? [];
  const unreadRumorsCount = rumors.filter((r) => r.is_new).length;
  const factionDynamics = (currentSave?.faction_dynamics ?? []).filter(
    (fd) => !currentSave?.fog_of_war || fd.known_by_player,
  );

  const handleTabClick = (next: DrawerTab) => {
    show(next);
    if (next === "gazette" && unreadRumorsCount > 0) {
      void markRumorsRead();
    }
  };

  // Sync live selectedNpc if store updates
  const liveSelectedNpc = selectedNpc
    ? npcs.find((n) => n.id === selectedNpc.id && n.save_id === currentSaveId && n.known_by_player) ?? null
    : null;

  if (!currentSave) return null;
  const quest=activeQuests.find(q=>String(q.id||q.title)===tracking) ?? mainQuests[0] ?? sideQuests[0];
  return (
    <>
      <aside className={"leaf"+(floating?" floating":"")} hidden={!visible} aria-label="手记侧页">
        <nav className="book-tabs" aria-label="手记索引">
          {pages.map(([id,label,icon])=>
            <button key={id} aria-current={tab===id || (tab==="archive" && id==="overview") ? "page" : undefined}
              onClick={()=>handleTabClick(id)}>
              <Ink name={icon}/><span>{label}</span>{id==="gazette" && unreadRumorsCount>0 && <sup>{unreadRumorsCount}</sup>}
            </button>)}
        </nav>
        <div className="leaf-title">
          {tab!=="overview" && <button aria-label="返回总览" onClick={()=>show("overview")}><Ink name="back"/></button>}
          <h2>{titles[tab]}</h2>
          {floating && <button aria-label="合上侧页" onClick={closeSide}><Ink name="x"/></button>}
        </div>
        <div className={"leaf-body leaf-"+tab} ref={body}>
          {tab==="contents" && <TurnIndex onJump={onJump} onEarlier={onEarlier}/>}
          {(tab==="overview" || tab==="archive") &&
            <Traveler archive={tab==="archive"} openArchive={()=>show("archive")} closeSide={closeSide}/>}
          {tab==="overview" && <>
            {quest && <button className="goal-slip" onClick={()=>show("scene")}>
              <span><Ink name="flag"/>追踪任务<Ink name="next"/></span>
              <strong>{quest.title}</strong>
              {(quest.progress || quest.desc) && <small>{quest.progress || quest.desc}</small>}
            </button>}
            <button className="atlas" onClick={()=>show("scene")} aria-label="查看场景与周边">
              <img src={mapArt} alt=""/>
              <span><Ink name="map"/>{currentSave.current_location||"当前场景"}<Ink name="next"/></span>
            </button>
          </>}
          {/* TAB 1: SCENE, MAIN/SIDE QUEST NOTICEBOARD & NEARBY LOCATIONS */}
          {tab === "scene" && (
            <>
              <PixelBox className="p-3 space-y-2">
                <div className="flex items-center gap-1.5 text-sm font-bold text-px-gold">
                  <Ink name="book"/>
                  <span>当前环境</span>
                </div>
                <div className="text-[13px] space-y-1.5 text-px-text">
                  <div>
                    <span className="text-px-muted font-bold">日期：</span>
                    {currentSave?.current_date || "—"}
                  </div>
                  <div>
                    <span className="text-px-muted font-bold">天时：</span>
                    {currentSave
                      ? `${currentSave.season} · ${currentSave.time_of_day} · ${currentSave.weather}`
                      : "—"}
                  </div>
                  <div>
                    <span className="text-px-muted font-bold">地点：</span>
                    <span className="font-bold">{currentSave?.current_location || "—"}</span>
                  </div>
                  {currentSave?.scene_summary && (
                    <div className="pt-1 text-xs text-px-muted leading-relaxed border-t border-px-border/35">
                      {currentSave.scene_summary}
                    </div>
                  )}
                </div>
              </PixelBox>

              {([["主线任务",mainQuests],["支线委托",sideQuests]] as const).map(([label,quests]) =>
                quests.length>0 && <section key={label} className="space-y-2">
                  <h3 className="text-px-gold">{label}</h3>
                  {quests.map((q, idx) => (
                      <div
                        key={`${q.id || q.title}-${idx}`}
                        className="border-b border-px-border pb-2.5 space-y-1"
                      >
                        <div className="flex items-start justify-between gap-1.5">
                          <span className="font-bold text-px-text text-[13px] leading-snug">
                            {q.title}
                          </span>
                          <button className="text-xs text-px-gold shrink-0 ml-auto" aria-pressed={quest===q}
                            onClick={()=>track(String(q.id||q.title))}>{quest===q?"追踪中":"追踪"}</button>
                          <button
                            type="button"
                            title="标记完成并从列表清除"
                            onClick={()=>{if(window.confirm("将「"+q.title+"」标记为完成并从列表移除？")) void removeQuest(q.id || q.title)}}
                            className="text-xs px-1 text-px-muted hover:text-px-danger shrink-0"
                          >
                            ✕
                          </button>
                        </div>
                        {q.progress && <div className="text-xs font-bold text-px-ok">{q.progress}</div>}
                        {q.desc && <div className="text-xs text-px-muted leading-relaxed">{q.desc}</div>}
                      </div>
                    ))}
                </section>
              )}

              {/* Nearby locations can be added to the draft without sending a turn. */}
              {nearbyLocations.length > 0 && (
                <PixelBox variant="subtle" className="p-3 space-y-2">
                  <div className="text-sm font-bold text-px-gold">
                    周边地点 ({nearbyLocations.length})
                  </div>
                  <div className="space-y-1.5">
                    {nearbyLocations.map((loc, idx) => (
                      <button type="button" title="填入行动" onClick={()=>planTravel(loc.name)}
                        key={`${loc.name}-${idx}`}
                        className="destination"
                      >
                        <span className="flex items-center justify-between gap-1">
                          <span className="font-bold text-[13px] text-px-text">{loc.name}</span>
                          <span className="text-xs text-px-gold font-bold shrink-0">
                            {[loc.travel_mode, loc.eta].filter(Boolean).join(" · ")}
                          </span>
                          <Ink name="plus"/>
                        </span>
                        {loc.desc && (
                          <span className="text-xs text-px-muted mt-0.5 line-clamp-2">{loc.desc}</span>
                        )}
                      </button>
                    ))}
                  </div>
                </PixelBox>
              )}
              <div className="pt-2 border-t border-px-border/60 space-y-2">
                <div className="flex items-center justify-between gap-1">
                  <span className="font-bold text-px-gold text-sm">活世界与未来预告</span>
                  <PixelButton size="sm" variant="secondary" onClick={onOpenDirector}>
                    推演 / 导演
                  </PixelButton>
                </div>

                {factionDynamics.length > 0 && (
                  <PixelBox variant="subtle" className="p-2.5 space-y-1.5">
                    <div className="font-bold text-px-gold text-xs">大陆势力动态</div>
                    {factionDynamics.slice(0, 4).map((fd, idx) => (
                      <div key={idx} className="bg-px-bg/75 border border-px-border p-2 text-xs">
                        <div className="font-bold text-px-text">
                          {fd.faction} {fd.date ? `(${fd.date})` : ""}
                        </div>
                        {(fd.counterpart || fd.stance || fd.interest) && (
                          <div className="text-px-gold mt-1">{[fd.counterpart && "与" + fd.counterpart, fd.stance, fd.interest].filter(Boolean).join(" · ")}</div>
                        )}
                        <div className="text-px-muted mt-0.5 leading-relaxed">{fd.summary}</div>
                      </div>
                    ))}
                  </PixelBox>
                )}

                {directorState && directorState.upcoming_forecasts.length > 0 && (
                  <PixelBox variant="subtle" className="p-2.5 space-y-1.5">
                    <div className="font-bold text-px-gold text-xs">
                      未来事件预告 ({directorState.upcoming_forecasts.length})
                    </div>
                    {directorState.upcoming_forecasts.slice(0, 4).map((fc) => {
                      const isMasked = !fc.revealed && directorState.fog_of_war;
                      return (
                        <div key={fc.id} className="bg-px-bg/75 border border-px-border p-2 space-y-1">
                          <div className="font-bold text-px-text text-xs">{fc.title}</div>
                          <div className="text-[11px] text-px-muted">
                            {fc.expected_date} · {fc.location}
                          </div>
                          {isMasked ? (
                            <button
                              type="button"
                              onClick={() => void revealForecast(fc.id)}
                              className="w-full py-2 px-2 border border-dashed border-px-highlight hover:border-px-gold text-xs text-px-gold font-bold"
                            >
                              查看剧透
                            </button>
                          ) : (
                            <div className="text-xs text-px-text leading-relaxed">
                              {fc.spoiler_detail}
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </PixelBox>
                )}
              </div>
            </>
          )}

          {/* TAB 2: PARCHMENT GAZETTE / RUMORS & NEWS (Item 3) */}
          {tab === "gazette" && (
            <PixelBox variant="parchment" className="p-3.5 space-y-3">
              {/* Vintage Medieval Gazette Masthead */}
              <div className="text-center border-b-2 border-double border-px-border/70 pb-2 space-y-1">
                <div className="text-base font-bold tracking-wider text-px-text">
                  斗罗风闻报
                </div>
                <div className="text-xs text-px-muted">
                  {currentSave?.current_date || "斗罗历"} · 发行地：{currentSave?.current_location || "大陆各地"}
                </div>
              </div>

              <div className="flex items-center justify-between gap-1.5">
                <PixelButton
                  size="sm"
                  variant="primary"
                  disabled={isPulsing || !currentSaveId}
                  onClick={() => void triggerWorldPulse()}
                >
                  {isPulsing ? "采风中..." : "打听风闻"}
                </PixelButton>
                <PixelButton
                  size="sm"
                  variant="secondary"
                  onClick={() => setGazetteModalOpen(true)}
                >
                  展开读报
                </PixelButton>
              </div>

              {rumors.length === 0 ? (
                <div className="text-xs text-px-muted text-center py-4">暂无风闻</div>
              ) : (
                <div className="space-y-2.5">
                  {rumors.map((rm) => {
                    const meta = RUMOR_CAT_META[rm.category] ?? RUMOR_CAT_META.rumor;
                    return (
                      <article
                        key={rm.id || rm.title}
                        className="bg-px-panel/85 border-2 border-px-border/75 p-2.5 space-y-1.5"
                      >
                        <div className="flex items-center justify-between gap-1.5">
                          <span className={`px-1.5 py-0.5 text-[11px] font-bold shrink-0 ${meta.cls}`}>
                            {meta.label}
                          </span>
                          <span className="text-[11px] text-px-muted truncate">
                            {rm.source} {rm.date ? `· ${rm.date}` : ""}
                          </span>
                        </div>
                        <h4 className="text-sm font-bold text-px-text leading-snug">{rm.title}</h4>
                        <p className="text-xs text-px-text/90 leading-relaxed">{rm.content}</p>
                        <div className="pt-1 border-t border-px-border/30 text-[11px] text-px-muted truncate">
                          📍 {rm.location || "大陆各地"}{rm.received_date && rm.received_date !== rm.date && " · " + rm.received_date + " 传到"}
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}
            </PixelBox>
          )}

          {/* TAB 3: LEATHER SATCHEL INVENTORY */}
          {tab === "inventory" && (
            <div className="space-y-2.5">
              <PixelBox variant="gold" className="px-3.5 py-2.5 flex items-center justify-between">
                <span className="text-sm font-bold text-px-muted">金魂币</span>
                <span className="font-bold text-base text-px-gold">◈ {character?.gold_coins ?? 0}</span>
              </PixelBox>

              {inv && (
                <>
                  <InventoryGroup
                    title="魂导器"
                    items={inv.soul_tools.map((x) => ({
                      name: x.name,
                      badge: x.tier,
                      meta: x.cost ? `消耗/驱动：${x.cost}` : "",
                      desc: x.effect,
                    }))}
                  />
                  <InventoryGroup
                    title="装备 / 奇物"
                    items={inv.equipment.map((x) => ({
                      name: x.name,
                      badge: x.grade,
                      meta: "",
                      desc: x.effect,
                    }))}
                  />
                  <InventoryGroup
                    title="消耗品"
                    items={inv.consumables.map((x) => ({
                      name: x.name,
                      badge: `×${x.quantity}`,
                      meta: "",
                      desc: x.desc,
                    }))}
                  />
                  <InventoryGroup
                    title="信物 / 剧情物品"
                    items={inv.tokens.map((x) => ({
                      name: x.name,
                      badge: x.origin,
                      meta: "",
                      desc: x.desc,
                    }))}
                  />
                </>
              )}
            </div>
          )}

          {/* TAB 4: NPCS + PINNED FAVORITE WATCHLIST LIVE WINDOW (Item 9) */}
          {tab === "npcs" && (
            <div className="space-y-3">
              {favoriteNpcs.length>0 && !people && <PixelBox variant="parchment" className="p-3 space-y-2.5">
                <div className="flex items-center justify-between gap-1.5 border-b border-px-border/50 pb-1.5">
                  <div className="text-sm font-bold text-px-gold">特别关注</div>

                </div>

                  <div className="space-y-2">
                    {favoriteNpcs.map((npc) => (
                      <div
                        key={`fav-${npc.id}`}
                        className="bg-px-panel border-2 border-px-gold/80 p-2.5 space-y-1.5"
                      >
                        <div className="flex items-center justify-between gap-1">
                          <button
                            type="button"
                            onClick={() => setSelectedNpc(npc)}
                            className="font-bold text-sm text-px-gold hover:underline truncate"
                          >
                            ★ {npc.name}
                          </button>
                          <div className="flex items-center gap-1.5 shrink-0">
                            <span className="text-xs px-1.5 py-0.5 bg-px-panel-alt border border-px-border/50 text-px-text">
                              {npc.relationship} ({npc.affinity})
                            </span>
                            <button
                              type="button"
                              title="取消特别关注"
                              onClick={() => void toggleNpcFavorite(npc.id, false)}
                              className="text-xs text-px-muted hover:text-px-danger"
                            >
                              ✕
                            </button>
                          </div>
                        </div>

                        <div className="text-xs text-px-text space-y-1 bg-px-bg/70 border border-px-border/50 p-2">
                          <div>
                            <span className="font-bold text-px-accent">📍 所在：</span>
                            <span className="font-bold">{npc.current_location || "行踪未明"}</span>
                          </div>
                          <div className="leading-relaxed">
                            <span className="font-bold text-px-ok">👁 正在：</span>
                            <span>{npc.current_activity || "暂无最新动态"}</span>
                          </div>
                          {npc.activity_updated_at && (
                            <div className="text-[11px] text-px-muted text-right">
                              {npc.activity_updated_at}
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
              </PixelBox>}

              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span>{people?"找到 "+knownNpcs.length+" 人":knownNpcs.length?"已结识 "+knownNpcs.length+" 人":""}</span>
                  <PixelButton
                    size="sm"
                    variant="secondary"
                    disabled={isPulsing || !currentSaveId}
                    onClick={() => void triggerWorldPulse()}
                  >
                    {isPulsing ? "推演中" : "刷新动态"}
                  </PixelButton>
                </div>
                {(people || knownNpcs.length>0) && <label className="turn-search"><Ink name="search"/>
                  <input type="search" aria-label="搜索人物" placeholder="姓名、身份或关系"
                    value={people} onChange={e=>setPeople(e.target.value)}/>
                </label>}
                {knownNpcs.length === 0 ? (
                  <PixelBox variant="subtle" className="p-3 text-xs text-px-muted text-center">
                    {people?"未找到匹配人物":"尚未结识人物"}
                  </PixelBox>
                ) : (
                  knownNpcs.map((npc) => {
                    const affPct = Math.max(0, Math.min(100, Math.round(((npc.affinity + 100) / 200) * 100)));
                    return (
                      <PixelBox
                        key={npc.id}
                        variant="subtle"
                        onClick={() => setSelectedNpc(npc)}
                        className="p-2.5 space-y-1.5 cursor-pointer hover:border-px-gold transition-colors"
                      >
                        <div className="flex items-center justify-between gap-1.5">
                          <div className="flex items-center gap-1.5 min-w-0">
                            <button
                              type="button"
                              title={npc.is_favorite ? "取消特别关注" : "加入特别关注（后台追踪行踪）"}
                              onClick={(e) => {
                                e.stopPropagation();
                                void toggleNpcFavorite(npc.id, !npc.is_favorite);
                              }}
                              className={`text-base leading-none shrink-0 ${
                                npc.is_favorite ? "text-px-gold" : "text-px-muted hover:text-px-gold"
                              }`}
                            >
                              {npc.is_favorite ? "★" : "☆"}
                            </button>
                            <span className="font-bold text-sm text-px-text truncate">{npc.name}</span>
                          </div>
                          <span className="text-xs px-1.5 py-0.5 bg-px-panel-alt border border-px-border/40 text-px-text shrink-0">
                            {npc.relationship} ({npc.affinity})
                          </span>
                        </div>
                        {npc.identity && <div className="text-xs text-px-muted">{npc.identity}</div>}
                        <div className="h-2.5 bg-px-bg border border-px-border">
                          <div
                            className={`h-full ${npc.affinity >= 0 ? "bg-px-ok" : "bg-px-danger"}`}
                            style={{ width: `${affPct}%` }}
                          />
                        </div>
                        {npc.affinity_monologue && (
                          <div className="text-xs text-px-text italic line-clamp-2">
                            “{npc.affinity_monologue}”
                          </div>
                        )}
                        <div className="flex items-center justify-between text-[11px] text-px-muted">
                          <span className="truncate">
                            {npc.current_location ? `📍 ${npc.current_location}` : ""}
                          </span>
                          <button className="shrink-0" aria-label={"查看"+npc.name+"的档案"}><Ink name="next"/></button>
                        </div>
                      </PixelBox>
                    );
                  })
                )}
              </div>
            </div>
          )}

          {tab==="memories" && <Chronicle key={currentSave.id} save={currentSave}/>}
        </div>
      </aside>

      {/* Expanded Full-Width Parchment Gazette Newspaper Modal */}
      {gazetteModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <PixelBox variant="parchment" className="w-full max-w-3xl max-h-[88vh] flex flex-col">
            <div className="px-5 py-4 border-b-4 border-double border-px-border flex items-center justify-between gap-3">
              <div>
                <h2 className="text-xl font-bold text-px-text mt-0.5">斗罗风闻报</h2>
                <div className="text-xs text-px-muted">
                  {currentSave?.current_date} · {currentSave?.current_location}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <PixelButton
                  size="sm"
                  variant="primary"
                  disabled={isPulsing}
                  onClick={() => void triggerWorldPulse()}
                >
                  {isPulsing ? "采风中..." : "↻ 发行新一期"}
                </PixelButton>
                <PixelButton size="sm" variant="ghost" onClick={() => setGazetteModalOpen(false)}>
                  ✕
                </PixelButton>
              </div>
            </div>

            <div className="overflow-y-auto p-5 grid grid-cols-1 md:grid-cols-2 gap-4">
              {rumors.length === 0 ? (
                <div className="col-span-full text-center text-sm text-px-muted py-10">
                  暂无最新风闻
                </div>
              ) : (
                rumors.map((rm) => {
                  const meta = RUMOR_CAT_META[rm.category] ?? RUMOR_CAT_META.rumor;
                  return (
                    <article
                      key={`modal-${rm.id || rm.title}`}
                      className={`bg-px-panel/90 border-2 border-px-border p-3.5 space-y-2 ${
                        rm.category === "headline" ? "md:col-span-2" : ""
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className={`px-2 py-0.5 text-xs font-bold ${meta.cls}`}>
                          {meta.label}
                        </span>
                        <span className="text-xs text-px-muted">
                          {rm.source} · {rm.date}
                        </span>
                      </div>
                      <h3 className="text-base font-bold text-px-text">{rm.title}</h3>
                      <p className="text-sm text-px-text/90 leading-relaxed">{rm.content}</p>
                      <div className="pt-1.5 border-t border-px-border/35 text-xs text-px-muted">
                        📍 {rm.location || "斗罗大陆"}{rm.received_date && rm.received_date !== rm.date && " · " + rm.received_date + " 传到"}
                      </div>
                    </article>
                  );
                })
              )}
            </div>
          </PixelBox>
        </div>
      )}

      <NpcDetailModal
        npc={liveSelectedNpc}
        onClose={() => setSelectedNpc(null)}
        onToggleFavorite={(npc) => void toggleNpcFavorite(npc.id, !npc.is_favorite)}
      />
    </>
  );
}

function InventoryGroup({title,items}: {
  title: string;
  items: { name: string; badge: string; meta: string; desc: string }[];
}) {
  if (!items.length) return null;
  return <section className="records">
    <h4>{title}</h4>
    {items.map((it,idx)=>{
      const line=<><span>{it.name}</span><small>{it.badge}</small></>;
      if (!it.meta && !it.desc) return <div key={idx} className="record-line">{line}</div>;
      return <details key={idx}>
        <summary className="record-line">{line}</summary>
        <div className="record-text">
          {it.meta && <b>{it.meta}</b>}
          {it.desc && <p>{it.desc}</p>}
        </div>
      </details>;
    })}
  </section>;
}

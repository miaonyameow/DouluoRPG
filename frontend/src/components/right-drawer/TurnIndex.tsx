import { useEffect, useRef, useState } from "react";
import { api } from "../../api/client";
import type { Passage, SearchPage } from "../../api/endpoints/reading";
import { useGameFields } from "../../store/gameStore";
import { excerpt } from "../center-stage/reading";
import { Ink } from "../Ink";

export function TurnIndex({onJump,onEarlier}:{onEarlier:()=>void;onJump:(id:number)=>void}) {
  const {currentSaveId:sid,messages,hasOlder,loadingOlder,isStreaming,isRollingBack,favoritesVersion,favorite} =
    useGameFields("currentSaveId","messages","hasOlder","loadingOlder","isStreaming","isRollingBack","favoritesVersion","favorite");
  const [query,search]=useState("");
  const [chapter,filter]=useState(0);
  const [favorites,toggle]=useState(false);
  const [offset,page]=useState(0);
  const [result,set]=useState<SearchPage>();
  const [error,report]=useState("");
  const [turn,open]=useState(0);
  const [reading,display]=useState<Passage>();
  const modal=useRef<HTMLDialogElement>(null);
  const last=messages.at(-1);
  useEffect(()=>{
    if (!sid) return;
    let active=true;
    const timer=setTimeout(()=>{
      api.searchTurns(sid,query,favorites,chapter,offset).then(data=>{
        if (!active) return;
        if (!data.items.length && offset) {page(0);return;}
        set(data);report("");
      }).catch(e=>{if(active)report(e.message)});
    },query?160:0);
    return ()=>{active=false;clearTimeout(timer)};
  },[sid,query,favorites,chapter,offset,last?.id,last?.content,favoritesVersion]);
  useEffect(()=>{
    if (!turn || !sid) return;
    let active=true;
    api.readPassage(sid,turn).then(data=>{
      if (!active) return;
      display(data);
      modal.current?.showModal();
      if (modal.current) modal.current.scrollTop=0;
    }).catch(e=>{if(active){report(e.message);open(0);modal.current?.close()}});
    return ()=>{active=false};
  },[sid,turn,last?.id]);
  function jump(id:number,n:number) {
    if (messages.some(m=>m.id===id)) onJump(id);
    else open(n);
  }
  async function mark(p:Passage) {
    if (!sid) return;
    const selection=window.getSelection()?.toString().trim();
    const text=p.favorite_text?"":excerpt(p.content,selection || "");
    try {await favorite(sid,p.id,text);display(old=>old?.id===p.id?{...p,favorite_text:text}:old);}
    catch(e){report(String(e))}
  }
  return <>
    <label className="turn-search">
      <Ink name="search"/>
      <input type="search" placeholder="全档搜索 · 正文、行动或 #回合" maxLength={150} aria-label="全档搜索"
        value={query} onChange={e=>{search(e.target.value);page(0);set(undefined);e.target.closest(".leaf-body")?.scrollTo(0,0)}}
        onKeyDown={e=>{if(!e.nativeEvent.isComposing && e.key==="Enter" && result?.items.length===1)jump(result.items[0].id,result.items[0].turn)}}/>
    </label>
    <div className="quick-actions">
      <select aria-label="篇章目录" className="pixel-input min-w-0 flex-1" value={chapter} onChange={e=>{filter(+e.target.value);page(0)}}>
        <option value={0}>全篇 · 每章 20 回合</option>
        {result?.chapters.map(c=><option key={c.chapter} value={c.chapter}>第 {c.chapter} 章 · {c.first}–{c.last}</option>)}
      </select>
      <button aria-pressed={favorites} onClick={()=>{toggle(!favorites);page(0)}}>收藏</button>
    </div>
    {error && <p role="alert">{error}</p>}
    <div className="turn-index">
      {result?.items.map(t=><button key={t.id} onClick={()=>favorites?open(t.turn):jump(t.id,t.turn)}>
        <strong>{t.favorite?"★ ":""}第 {t.turn} 回合</strong><span>{t.excerpt}</span>
      </button>)}
      {result && !result.items.length && <p>{favorites?"没有匹配的收藏，可在正文末尾添加。":"没有匹配的正文"}</p>}
      {!!offset && <button className="earlier" onClick={()=>page(offset-30)}>较新一页</button>}
      {result?.more && <button className="earlier" onClick={()=>page(offset+30)}>较早一页</button>}
      {hasOlder && !favorites && !chapter && !query && <button className="earlier" disabled={loadingOlder || isStreaming || isRollingBack} onClick={onEarlier}>
        {loadingOlder?"载入中…":"向正文载入更早回合"}</button>}
    </div>
    <dialog className="passage-dialog" ref={modal} onClose={()=>{open(0);display(undefined)}}>
      {reading && <>
        <div className="quick-actions">
          <button disabled={reading.turn<=1} onClick={()=>open(reading.turn-1)}>上一回</button>
          <button disabled={reading.turn>=(last?.turn_index||0)} onClick={()=>open(reading.turn+1)}>下一回</button>
          <button onClick={()=>void mark(reading)}>{reading.favorite_text?"取消收藏":"收藏此回"}</button>
          <button onClick={()=>modal.current?.close()}>合上</button>
        </div>
        <h3>第 {reading.turn} 回合 · {reading.action || "序幕"}</h3>
        {reading.favorite_text && <blockquote>★ {reading.favorite_text}</blockquote>}
        <p className="whitespace-pre-wrap">{reading.content}</p>
      </>}
    </dialog>
  </>;
}

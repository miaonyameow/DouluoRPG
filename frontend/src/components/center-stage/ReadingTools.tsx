import { useState } from "react";
import type { MessageItem, SaveItem } from "../../api/client";
import { useGameFields } from "../../store/gameStore";
import { recap, excerpt } from "./reading";

export function Recap({save}:{save:SaveItem}) {
  const {memories,recapTurn}=useGameFields("memories","recapTurn");
  const {recent,pending,tasks}=recap(save,memories);
  if (!save.current_turn || !(recent.length || pending.length || tasks.length)) return null;
  return <details className="recap" key={save.current_turn} open={save.current_turn===recapTurn}>
    <summary>前情回顾 · 第 {save.current_turn} 回合{pending.length>0 && " · 有未了事项"}</summary>
    <div>
      {recent.map(m=><p key={m.id}>#{m.end_turn}　{m.event?.title || m.summary_text.slice(0,160)}</p>)}
      {pending.map(m=><p key={m.id}><b>未了</b>　{m.event?.title || m.summary_text.slice(0,130)}</p>)}
      {tasks.map(q=><p key={q.id||q.title}><b>目标</b>　{q.title} {q.progress}</p>)}
      <button onClick={e=>e.currentTarget.closest("details")?.removeAttribute("open")}>继续阅读 ↓</button>
    </div>
  </details>;
}

export function FavoriteButton({msg}:{msg:MessageItem}) {
  const {favorite}=useGameFields("favorite");
  const [error,report]=useState("");
  return <button className="turn-favorite" aria-pressed={!!msg.favorite_text}
    title="可在正文中先选取一段文字，最多收藏 1000 字"
    onMouseDown={e=>e.preventDefault()}
    onClick={async ()=>{
      const text=msg.favorite_text?"":excerpt(msg.content,window.getSelection()?.toString() || "");
      try {await favorite(msg.save_id,msg.id,text);report("");}
      catch {report("保存失败，请重试");}
    }}>{error || (msg.favorite_text?"★ 已收藏":"☆ 收藏本回或选段")}</button>;
}

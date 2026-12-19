import {Slot} from "../../mods/Slot";
import {useMode,changeMode} from "./RollReceipt";
import {modes,visibleRoll} from "./rollDisplay";
import { useRef, useState } from "react";
import { requestJson } from "../../api/http";
import { useGameFields } from "../../store/gameStore";
import "./growth.css";

type Sheet = {
  history:{turn:number;text:string}[]; revision:number; difficulty:string;
  fate:number; reroll:number; enabled:boolean; level:number; fatigue:number;
  cards:{group:string;title:string;hint:string;action:string;disabled?:boolean}[];
  stats:Record<string,{score:number;bonus:number;sources:string}>;
};

export function Growth({blocked}:{blocked:boolean}) {
  const {currentSaveId,setDraftInput,draftInput} = useGameFields("currentSaveId","setDraftInput","draftInput");
  const {regenerateTurn} = useGameFields("regenerateTurn");
  const [name,rename] = useState("");
  const [idea,design] = useState("");
  const mode=useMode();
  const [busy,wait]=useState(false);
  async function adjust(name:string) {
    if (!data) return;
    wait(true);
    try { set(await requestJson<Sheet>("/api/saves/"+currentSaveId+"/growth/difficulty?name="+encodeURIComponent(name)+"&expected="+data.revision,{method:"PUT"})) }
    catch(e){ report(String(e)) }
    finally{ wait(false) }
  }
  const dialog = useRef<HTMLDialogElement>(null);
  const [data,set] = useState<Sheet>();
  const [error,report] = useState("");
  function draft(text:string){
    if(draftInput.trim() && !window.confirm("替换当前未发送的行动？")) return;
    setDraftInput(text);dialog.current?.close();
  }
  async function open(){
    set(undefined); report(""); dialog.current?.showModal();
    try {set(await requestJson<Sheet>("/api/saves/"+currentSaveId+"/growth"))}
    catch(e){report(String(e))}
  }
  return <>
    <button type="button" className="growth-trigger" disabled={blocked} onClick={open}>魂师成长 ↗</button>
    <dialog className="training" ref={dialog}>
      <header><strong>魂师成长　{data && "Lv."+data.level}</strong>
        <button type="button" onClick={()=>dialog.current?.close()}>合上</button></header>
      {error || !data ? <p>{error || "正在翻阅…"}</p> : <>
        <div className="roll-options">
          <label>难度 <select aria-label="成长难度" disabled={busy} value={data.difficulty} onChange={e=>void adjust(e.target.value)}>
            <option value="剧情">剧情 +3</option><option value="标准">标准</option><option value="硬核">硬核 −3</option>
          </select></label>
          <label>骰点 <select aria-label="骰点显示" value={mode} onChange={e=>changeMode(modes[e.target.selectedIndex])}>
            {modes.map(m=><option key={m}>{m}</option>)}</select></label>
        </div>
        {mode!=="小说" && <details className="plans"><summary>近期公开判定 · {data.history.length}</summary>
          {data.history.map(h=><p key={h.turn}>第 {h.turn} 回　{visibleRoll(h.text,mode)}</p>)}</details>}
        <h4>六维根基 · 点开查看来源</h4>
        <div className="aptitudes">{Object.entries(data.stats).map(([stat,row])=>
          <details key={stat}><summary>{stat}　{row.score} <b>{row.bonus>=0?"+":""}{row.bonus}</b></summary>
            {row.sources}</details>)}</div>
        <p>绿色数值为 D20 加值。每 10 点专项训练提升 1 点属性，最多提升 6 点。</p>
        <h4>疲劳 {data.fatigue} / 100　命运点 {data.fate} / 5</h4>
        {data.reroll>0 && <button onClick={()=>{
          if(confirm("消耗 1 命运点重写本回合？接受新骰点，可能更差。")){
            dialog.current?.close();void regenerateTurn(data.reroll,true);
          }
        }}>重掷最新回合 · 消耗 1 点</button>}
        <p>{!data.enabled?"当前角色未启用魂师成长。":data.cards.some(c=>c.group==="交锋")?
          "切磋中 · 任一方架势归零时结束，选择结束切磋可提前收手。":
          "选取计划后发送执行。疲劳达 90 需休息，拟态修炼需在学院或训练场。十级瓶颈可进入猎魂。"}</p>
        {[...new Set(data.cards.map(c=>c.group))].map(group=><details className="plans" key={group}>
          <summary>{group}</summary>
          {data.cards.filter(c=>c.group===group).map(c=><button type="button" key={c.action}
            disabled={blocked || c.disabled} onClick={()=>{draft(c.action)}}>
            <strong>{c.title}</strong><small>{mode==="透明"?c.hint:c.hint.replace(/^.*?完全成功 [\d.]+% · /,"")}</small></button>)}
        </details>)}
        {data.enabled && !data.cards.some(c=>c.group==="交锋") && <details className="plans"><summary>开创魂技</summary>
          <p>每次研究消耗 5 点魂力，积满 100 点后学会。后续可从魂技页继续。</p>
          <input aria-label="魂技名称" placeholder="魂技名称" maxLength={18} value={name} onChange={e=>rename(e.target.value)}/>
          <input aria-label="魂技原理" placeholder="如何运用武魂？" maxLength={100} value={idea} onChange={e=>design(e.target.value)}/>
          <button type="button" disabled={!name.trim() || idea.trim().length<2 || (name+idea).includes("｜")}
            onClick={()=>{draft("【成长】研究｜"+name.trim()+"｜"+idea.trim())}}>拟定研究</button>
        </details>}
      </>}
    <Slot name="growth"/>
    </dialog>
  </>;
}

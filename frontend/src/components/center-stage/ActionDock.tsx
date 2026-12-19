import {Slot} from "../../mods/Slot";
import { Living } from "./Living";
import { Growth } from "./Growth";
import { actions, directive, pacing } from "./actions";
import { useEffect, useRef, useState } from "react";
import { useGameFields } from "../../store/gameStore";
import { Ink } from "../Ink";

const fast = (s:string) => /^(⏩|快进)/.test(s);
const clean = (s:string) => s.replace(/^⏩\s*/, "").trim();

function SuggestionPicker({choices, onPick, onRun}: {
  choices: string[];
  onPick: (text:string)=>void;
  onRun: (text:string)=>void;
}) {
  const [open,setOpen] = useState(false);
  const picker = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const label = open ? "收起行动建议" : "展开行动建议";

  useEffect(()=>{
    if (!open) return;
    const dismiss = (e:Event) => {
      if (!picker.current?.contains(e.target as Node)) setOpen(false);
    };
    const escape = (e:KeyboardEvent) => {
      if (e.key!=="Escape" || e.isComposing) return;
      e.preventDefault();
      setOpen(false);
      trigger.current?.focus({preventScroll:true});
    };
    document.addEventListener("pointerdown",dismiss);
    document.addEventListener("focusin",dismiss);
    document.addEventListener("keydown",escape);
    return ()=>{
      document.removeEventListener("pointerdown",dismiss);
      document.removeEventListener("focusin",dismiss);
      document.removeEventListener("keydown",escape);
    };
  },[open]);

  return <div ref={picker}>
    <button className="suggestion-toggle" ref={trigger} type="button"
      aria-label={label} title={label} aria-expanded={open} aria-controls={open ? "action-suggestions" : undefined}
      onClick={()=>setOpen(!open)}>
      <Ink name="feather"/><span>行动</span><Ink name="down"/>
    </button>
    {open && <div className="paths" id="action-suggestions" role="group" aria-label="行动建议">
      <div className="quick-actions">{actions.map(text=>
        <button key={text} type="button" onClick={()=>{setOpen(false);onPick(text)}}>{text}</button>)}</div>
      {choices.map((choice,i)=><div className="path" key={i}>
        <button type="button" title="填入输入框，可修改" onClick={()=>{setOpen(false);onPick(choice)}}>
          <b>{fast(choice)?"»":["Ⅰ","Ⅱ","Ⅲ","Ⅳ","Ⅴ","Ⅵ"][i] || i+1}</b>
          <span>{clean(choice)}</span>
        </button>
        <button type="button" aria-label={"直接执行建议 "+(i+1)} title="直接执行"
          onClick={()=>{setOpen(false);onRun(choice)}}>
          <Ink name="arrow"/>
        </button>
      </div>)}
    </div>}
  </div>;
}

export function ActionDock({choices, blocked}: {choices:string[];blocked:boolean}) {
  const {draftInput,setDraftInput,sendTurn,storyFontSize,isStreaming,isRollingBack,isSettling} =
    useGameFields("draftInput","setDraftInput","sendTurn","storyFontSize","isStreaming","isRollingBack","isSettling");
  const [tempo, setTempo] = useState<keyof typeof pacing>("正常");
  const [extra, setExtra] = useState("");
  const [staged,setStaged] = useState("");
  const input=useRef<HTMLTextAreaElement>(null);

  function compose(text:string) {
    const draft = draftInput===staged ? "" : draftInput.trimEnd();
    const next = [draft,clean(text)].filter(Boolean).join("，");
    setStaged(draft ? "" : next);
    setDraftInput(next);
    requestAnimationFrame(()=>{input.current?.focus();input.current?.setSelectionRange(next.length,next.length)});
  }
  function submit(suggestion?:string) {
    const text=(suggestion ? clean(suggestion) : draftInput).trim();
    if (!text || blocked) return;
    const skip = suggestion ? fast(suggestion) : text===staged && choices.some(c=>fast(c) && clean(c)===text);
    if (!suggestion || (draftInput===staged && staged===text)) setDraftInput("");
    setStaged("");
    void sendTurn(text, directive(tempo, extra, skip, text));
    setTempo("正常");
    setExtra("");
  }
  const {saves,currentSaveId}=useGameFields("saves","currentSaveId");
  if(saves.find(s=>s.id===currentSaveId)?.required_mods?.some(m=>m.error))return null;
  return <section className={"action-dock size-"+storyFontSize} aria-label="行动">
    <Living blocked={blocked}/>
    {!blocked && <Slot name="action"/>}
    <Growth blocked={blocked}/>
    <details className="pace-picker">
      <summary>本回合节奏 · {tempo}{extra.trim() && " · 已加导演指令"}</summary>
      <div>
        <div className="quick-actions">{(Object.keys(pacing) as (keyof typeof pacing)[]).map(p=>
          <button key={p} type="button" aria-pressed={p===tempo} onClick={()=>setTempo(p)}>{p}</button>)}</div>
        <input aria-label="临时导演指令" value={extra} maxLength={250} placeholder="临时导演指令，只发给模型，不写入对白"
          onChange={e=>setExtra(e.target.value)} />
        <button onClick={e=>e.currentTarget.closest("details")?.removeAttribute("open")}>收起</button>
      </div>
    </details>
    <form className="composer" onSubmit={e=>{e.preventDefault();submit()}}>
      {!blocked &&  <SuggestionPicker choices={choices} onPick={compose} onRun={submit}/>}
      <textarea ref={input} aria-label="自由行动" title="Enter 发送，Shift + Enter 换行"
        value={draftInput} onChange={e=>{setDraftInput(e.target.value);setStaged("")}}
        onKeyDown={e=>{
          if(e.key==="Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {e.preventDefault();submit()}
        }}
        disabled={isStreaming || isRollingBack} rows={1} placeholder="写下你的行动或对白…"/>
      <button className="write" type="submit" disabled={blocked || !draftInput.trim()}>
        <Ink name="send"/>{isStreaming?"生成中":isRollingBack?"回溯中":isSettling?"结算中":"发送"}
      </button>
    </form>
  </section>;
}

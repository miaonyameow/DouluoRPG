import { useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { AvatarConfig } from "../../../api/client";
import { Ink } from "../../Ink";
import { fromLook, groups, inkLook, palettes, randomLook, toLook, type Dye, type Layer, type Look } from "./model";
import { exportImage, formats, Portrait } from "./Portrait";
import { scenes } from "./renderer";


function Palette({field,look,choose}:{field:Dye;look:Look;choose:(color:string)=>void}){
  const [name,colors]=palettes[field];
  const unavailable=(!look.extra && (field==="charm"||field==="metal")) ||
    (!look.mantle && (field==="cape"||field==="trim")) ||
    (!look.outfit && (field==="coat"||field==="boot")) || (look.style===7 && field==="hair");
  return <fieldset className="wd-dyes" disabled={unavailable} aria-label={name}>
    <strong>{name}</strong>
    {colors.map((color,i)=>{
      const [r,g,b]=color.slice(1).match(/../g)!.map(n=>parseInt(n,16));
      return <button key={color} style={{backgroundColor:color,color:r*.3+g*.6+b*.1>159?"#382942":"#fff8e7"}}
        aria-pressed={look[field]===color} aria-label={name+" "+(i+1)}
        onClick={()=>choose(color)}>{look[field]===color && "✓"}</button>;
    })}
    <label style={colors.includes(look[field])?{}:{background:look[field]}} title={"自定义"+name}>
      <Ink name="drop"/><input aria-label={"自定义"+name} type="color" value={look[field]} onChange={e=>choose(e.target.value)}/>
    </label>
  </fieldset>;
}

function ExportPanel({look,head,back}:{look:Look;head:boolean;back:()=>void}){
  const [format,setFormat]=useState(head?2:0);
  const [alpha,setAlpha]=useState(look.bg===4);
  const {url,size}=exportImage(look,format,alpha);
  return <section className="wd-export">
    <div className="wd-bar"><h2 id="wd-title">导出角色</h2><button onClick={back}><Ink name="back"/>返回捏人</button></div>
    <div className="wd-grid"><img src={url} alt="角色 PNG 预览"/></div>
    <div className="wd-choices">{formats.map((label,i)=><button key={label} onClick={()=>setFormat(i)}
      aria-pressed={format===i}>{label}</button>)}</div>
    <label><input type="checkbox" disabled={look.bg===4} checked={alpha}
      onChange={e=>setAlpha(e.target.checked)}/> 透明背景</label>
    <a className="wd-primary" download={"斗罗手记-"+groups[2][3][look.style]+"-"+size+".png"} href={url}>
      <Ink name="save"/>下载 PNG · {size}
    </a>
  </section>;
}

type Draft={look:Look;locks:Layer[]};
export function Wardrobe({value,onClose,onApply,saveLabel="使用形象"}:{
  value:AvatarConfig; onClose:()=>void; onApply:(avatar:AvatarConfig)=>void|Promise<void>; saveLabel?:string;
}){
  const dialog=useRef<HTMLDialogElement>(null);
  const [start]=useState(()=>toLook(value));
  const [draft,setDraft]=useState<Draft>({look:start,locks:[]});
  const {look,locks}=draft;
  const [history,setHistory]=useState<Draft[]>([]);
  const [active,setActive]=useState(2);
  const [head,setHead]=useState(false);
  const [exporting,setExporting]=useState(false);
  const [saving,setSaving]=useState(false);
  const [error,setError]=useState("");
  const [layer,title,,names,fields]=groups[active];
  const locked=locks.includes(layer);
  useLayoutEffect(()=>{
    const el=dialog.current!;
    el.showModal();
    return ()=>el.close();
  },[]);
  function change(next:Look,nextLocks=locks){
    setHistory(prev=>[...prev.slice(-59),draft]);
    setDraft({look:next,locks:nextLocks});
  }
  const select=(id:number)=>change({...look,[layer]:id});
  const close=()=>{if(!saving)exporting?setExporting(false):onClose()};
  async function apply(){
    if(saving)return;
    setError("");setSaving(true);
    try{
      await onApply(fromLook(look,value));
      onClose();
    }catch(err){
      setError(err instanceof Error?err.message:"保存失败，请重试。");
      setSaving(false);
    }
  }
  return createPortal(<dialog ref={dialog} className="wardrobe" aria-labelledby="wd-title"
    onCancel={e=>{e.preventDefault();close()}}>
    {exporting?<ExportPanel look={look} head={head} back={close}/>:
    <fieldset disabled={saving}>
      <div className="wd-bar">
        <h2 id="wd-title">像素捏人工坊</h2>
        <button disabled={!history.length} onClick={()=>{
          setDraft(history[history.length-1]);setHistory(history.slice(0,-1));
        }}><Ink name="undo"/>撤销</button>
        <button onClick={()=>change(start,[])}>还原</button>
        <button aria-label="取消捏人" onClick={close}><Ink name="x"/></button>
      </div>
      <div className="wd-book">
        <section className="wd-left">
          <div className="wd-grid wd-hero">
            <Portrait look={look} head={head} label={head?"头像预览":"全身预览"}/>
            <button onClick={()=>setHead(!head)}>{head?"看全身":"看头像"}</button>
          </div>
          <div className="wd-choices" role="group" aria-label="背景">
            {scenes.map((label,bg)=><button key={label} aria-pressed={look.bg===bg}
              onClick={()=>change({...look,bg})}>{label}</button>)}
          </div>
          <div className="wd-actions">
            <button onClick={()=>change(randomLook(look,locks))}><Ink name="spark"/>随机搭配</button>
            <button onClick={()=>setExporting(true)}><Ink name="save"/>导出角色</button>
          </div>
        </section>
        <section className="wd-right">
          <div className="wd-layers" role="group" aria-label="部件">
            {groups.map(([key,label,bg],i)=>{
              const empty=key==="style"?look.style===7:key!=="face"&&look[key]===0;
              return <button key={key} style={{backgroundColor:bg}} aria-pressed={i===active}
                aria-label={label} title={groups[i][3][look[key]]} onClick={()=>setActive(i)}>
                {empty?<span>—</span>:<Portrait look={look} part={key}/>}
                {label}{locks.includes(key)&&<sup>◆</sup>}
              </button>;
            })}
          </div>
          <div className="wd-heading">
            <h3>{title} · {names[look[layer]]}</h3>
            {layer==="style"&&<button aria-pressed={look.style===7} onClick={()=>select(7)}>无发</button>}
            <button aria-pressed={locked} onClick={()=>change(look,locked?locks.filter(k=>k!==layer):[...locks,layer])}>
              {locked?"已锁定":"随机时锁定"}</button>
          </div>
          <div className="wd-options">
            {names.map((name,i)=>layer==="style"&&i===7?null:
              <button key={name} aria-pressed={look[layer]===i} onClick={()=>select(i)}>
                <Portrait look={{...look,[layer]:i}} option={layer}/>{name}
              </button>)}
          </div>
          {fields.map(field=><Palette key={field} field={field} look={look}
            choose={color=>change({...look,[field]:color})}/>)}
        </section>
      </div>
      {error&&<p role="alert">{error}</p>}
      <div className="wd-foot">
        <button onClick={()=>change(inkLook,[])}>蓝黑齐刘海套装</button>
        <button onClick={close}>取消</button>
        <button className="wd-primary" onClick={()=>void apply()}>{saving?"保存中…":saveLabel}</button>
      </div>
    </fieldset>}
  </dialog>,document.body);
}


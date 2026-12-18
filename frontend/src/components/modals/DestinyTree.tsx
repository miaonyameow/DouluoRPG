import { useEffect, useState } from "react";
import { api, type SaveItem } from "../../api/client";
import type { Destiny, WorldLine, Anchor } from "../../api/endpoints/destiny";
import { lineage } from "./lineage";
import "./destiny.css";

type Editor = {type:"pin";path:WorldLine} | {type:"fork";anchor:Anchor};

function Compare({paths}:{paths:WorldLine[]}) {
  const [a,chooseA]=useState(paths[0].id);
  const [b,chooseB]=useState(paths[1].id);
  return <details className="destiny-compare">
    <summary>对照两条世界线</summary>
    <div className="grid grid-cols-2 gap-2">
      {[a,b].map((id,i)=>{
        const p=paths.find(x=>x.id===id)??paths[i];
        const other=paths.find(x=>x.id===(i?a:b))??paths[1-i];
        return <div key={i} className="min-w-0">
          <select aria-label={"对照存档"+(i+1)} value={p.id} onChange={e=>(i?chooseB:chooseA)(+e.target.value)}>
            {paths.map(x=><option key={x.id} value={x.id}>#{x.id} {x.name}</option>)}
          </select>
          <p>{p.hero} · 第 {p.current_turn} 回合</p>
          <p>{p.current_date}</p><p>{p.current_location}</p>
          <p>金魂币 {p.gold_coins} · 已结识 {p.known} 人</p>
          <p>近期履约 {p.honored} 次</p>
          <p>{p.affiliations.join(" · ") || "暂无地方身份"}</p>
          <h4>人物分歧</h4>
          {Object.entries(p.fates).filter(([name,v])=>other.fates[name]!==v).map(([name,v])=><p key={name}>{name} · {v}</p>)}
          <h4>不同选择与后果</h4>
          {p.events.filter(x=>!other.events.includes(x)).map((x,j)=><p key={j}>{x}</p>)}
          {p.moments.map((text,i)=><p key={i}>◇ {text}</p>)}
        </div>;
      })}
    </div>
  </details>;
}

export function DestinyTree({current,onFork,disabled,onBusy}:{
  current:number|null; onFork:(copy:SaveItem)=>Promise<void>; disabled:boolean; onBusy:(busy:boolean)=>void
}) {
  const [tree,set]=useState<Destiny>();
  const [editor,edit]=useState<Editor>();
  const [title,label]=useState("");
  const [note,describe]=useState("");
  const [turn,target]=useState(0);
  const [cover,paint]=useState("竹");
  const [notice,say]=useState("");
  useEffect(()=>{
    let active=true;
    api.destiny().then(data=>{if(active)set(data)}).catch(e=>{if(active)say(e.message)});
    return ()=>{active=false};
  },[]);
  const select=(next:Editor)=>{
    edit(next);say("");describe("");paint("竹");
    if (next.type==="pin") {
      label("第 "+next.path.current_turn+" 回合");target(next.path.current_turn);
    } else label(next.anchor.title.slice(0,50)+" · 新路");
  };
  async function act(action:()=>Promise<string>) {
    onBusy(true);
    try {
      say("正在处理…");
      const message=await action();
      edit(undefined);
      set(await api.destiny());
      say(message);
    } catch(e) {say(e instanceof Error?e.message:"操作未完成，请刷新后重试");}
    finally {onBusy(false)}
  }
  function submit(item:Editor) {
    return act(async()=>{
      if (item.type==="pin") {
        await api.anchor(item.path,turn,title.trim(),note);
        return "已保存永久锚点，可以从这里开启新的世界线。";
      }
      const copy=await api.fork(item.anchor.id,title.trim(),cover,note);
      await onFork(copy);
      return "已创建独立分支";
    });
  }
  return <section className="destiny">
    <p>从当前进度或可回溯回合留下一份完整存档。锚点不会随回合过期，分支独立推进。请另行导出重要锚点。</p>
    <div className="destiny-row">
      <button disabled={disabled} onClick={()=>void act(async()=>"已刷新")}>刷新</button>
      {notice && <span role="status">{notice}</span>}
    </div>
    {tree && tree.paths.length>1 && <Compare paths={tree.paths}/>}
    {!tree && !notice && <p>正在展开命运树…</p>}
    {tree && !tree.paths.length && !tree.anchors.length && <p>创建第一份存档后，可在这里保留重要时刻。</p>}
    {tree && lineage(tree).map(item=>{
      const active=item.type==="save" ? editor?.type==="pin" && editor.path.id===item.data.id :
        editor?.type==="fork" && editor.anchor.id===item.data.id;
      return <article key={item.type+item.data.id} data-kind={item.type}
        style={{marginInlineStart:Math.min(item.depth,5)*13}} aria-current={item.type==="save" && current===item.data.id}>
        {item.type==="save" ? <>
          <div className="destiny-row">
            <b className="seal" data-sigil={item.data.cover}>{item.data.cover||"卷"}</b>
            <strong>{item.data.name}{current===item.data.id?" · 当前":""}</strong>
            <button disabled={disabled} onClick={()=>select({type:"pin",path:item.data})}>留锚点</button>
          </div>
          <p>#{item.data.id}　{item.data.current_location} · 第 {item.data.current_turn} 回合</p>
        </> : <>
          <strong>◇ {item.data.title}</strong>
          <p>源自「{item.data.source_name}」第 {item.data.turn} 回合 · {Math.ceil(item.data.bytes/1024)} KiB
            {item.data.source_id===null && " · 原档已删除"}</p>
          <div className="destiny-row">
            <button className="library-mode" disabled={disabled} onClick={()=>select({type:"fork",anchor:item.data})}>开辟分支</button>
            <a href={"/api/destiny/anchors/"+item.data.id+"/export"} download>导出锚点</a>
            <button disabled={disabled} onClick={()=>{
              const id=item.data.id;
              if (window.confirm("永久删除锚点「"+item.data.title+"」？已开辟的分支会保留，并成为独立存档。"))
                void act(async()=>{await api.removeAnchor(id);return "已删除锚点"});
            }}>删除</button>
          </div>
        </>}
        {item.data.note && <p>{item.data.note}</p>}
        {editor && active && <form onSubmit={e=>{e.preventDefault();if(!disabled && title.trim())void submit(editor)}}>
          {editor.type==="pin" ? <label>保存时刻
            <select value={turn} onChange={e=>{target(+e.target.value);label("第 "+e.target.value+" 回合")}}>
              {editor.path.turns.map((n,i)=><option key={n} value={n}>第 {n} 回合{i?" · 回合末":" · 当前进度"}</option>)}
            </select></label> :
            <div className="destiny-row">封签 {["竹","月","雪","焰"].map(c=>
              <button key={c} type="button" aria-pressed={c===cover} onClick={()=>paint(c)}>{c}</button>)}</div>}
          <label>{editor.type==="pin"?"锚点名称":"分支名称"}
            <input value={title} required maxLength={60} onChange={e=>label(e.target.value)}/></label>
          <label>备注<input placeholder="记下这个选择…" maxLength={300} value={note} onChange={e=>describe(e.target.value)}/></label>
          <div className="destiny-row">
            <button className="library-mode" disabled={disabled || !title.trim()} type="submit">
              {editor.type==="pin"?"保存锚点":"创建并载入分支"}
            </button>
            <button type="button" disabled={disabled} onClick={()=>edit(undefined)}>取消</button>
          </div>
          {notice && <small>{notice}</small>}
        </form>}
      </article>;
    })}
  </section>;
}

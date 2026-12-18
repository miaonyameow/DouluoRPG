import { useEffect, useState } from "react";
import { api, type MartialSoulCatalogItem } from "../../../api/client";
import { CharacterCreatorWizard } from "../CharacterCreatorWizard";
import { ERA_META } from "./rules";
import { defaultOrigin, eligible, options, paths, randomName, startCard, type Origin, type Path } from "./origins";
import { readDraft, storeDraft } from "./localDraft";
import type { CharacterCreatorWizardProps } from "./payload";
import "./origins.css";

const key = "douluo.start.v1";
function load() {
  try {
    const saved = JSON.parse(localStorage.getItem(key) || "null");
    if (saved && Object.hasOwn(paths,saved.mode) && Object.hasOwn(ERA_META,saved.card.era)) return saved;
  } catch { /* Storage may be disabled. */ }
  return {mode:readDraft().step ? "free" : "quick",card:defaultOrigin};
}
export function resetOrigins() {
  try { localStorage.removeItem(key); } catch { /* In-memory reset still works. */ }
  storeDraft();
}

export function Origins({ onSubmitCreate, ready, busy }: CharacterCreatorWizardProps & {ready:boolean;busy:boolean}) {
  const [saved] = useState(load);
  const [mode, setMode] = useState<Path>(saved.mode);
  const [card, set] = useState<Origin>(saved.card);
  const [all, catalog] = useState<MartialSoulCatalogItem[]>([]);
  const [error, report] = useState("");
  const [storageError, warn] = useState(false);
  const [preview, show] = useState(false);
  useEffect(()=>{
    api.getMartialSoulsCatalog().then(x=>catalog(x.items)).catch(()=>report("读取武魂库失败，请重新打开建卡。"));
  },[]);
  useEffect(()=>{
    try { localStorage.setItem(key,JSON.stringify({mode,card})); } catch {warn(true);}
  },[mode,card]);

  const pool = eligible(all,card.era);
  const fate = mode==="fate";
  const reveal = !fate || card.seed!==0;
  const payload = reveal && pool.length && mode!=="free" ? startCard(mode,card,pool) : null;
  const change = (patch:Partial<Origin>)=>set(old=>({...old,...patch}));
  const roll = () => Math.floor(Math.random()*0x7ffffffe)+1;
  const index = () => Math.floor(Math.random()*4);
  const play = async (data: Parameters<typeof onSubmitCreate>[0])=>{
    try {
      await onSubmitCreate(data);
      if (mode==="free") storeDraft();
      try {localStorage.removeItem(key);} catch { /* Ignore disabled storage. */ }
    } catch (e) {
      if (mode === "free") throw e;
      report(e instanceof Error ? e.message : "保存失败，请重试");
    }
  };
  return <>
    <nav className="origin-tabs" aria-label="建卡方式">
      {(Object.keys(paths) as Path[]).map(p=><button key={p} disabled={busy} aria-pressed={mode===p}
        onClick={()=>{setMode(p);show(false);change({choice:""});report("");}}>{paths[p]}</button>)}
    </nav>
    {error && <p role="alert">{error}</p>}
    {storageError && <p>浏览器无法保存草稿，请保持页面打开。</p>}
    {mode==="free" ? <CharacterCreatorWizard onSubmitCreate={play}/> :
      <fieldset className="origin" disabled={busy}>
        <p>{fate?"六岁那年，觉醒仪式即将开始。出身和机缘将影响本地抽取的结果。":
          mode==="quick"?"挑一个武魂，余下交给手记。可切到自由建卡选 MOD。":"选择身世与志向，手记会为你补齐起始档案。"} 草稿保存在本浏览器。</p>
        <div className="origin-fields">
          <label>时代<select value={card.era} onChange={e=>change({era:e.target.value as Origin["era"],soul:"",seed:0,choice:""})}>
            {Object.entries(ERA_META).map(([k,v])=><option value={k} key={k}>{v.label}</option>)}</select></label>
          <label>姓名<input placeholder="无名旅者" maxLength={60} value={card.name} onChange={e=>change({name:e.target.value})}/></label>
          <label>性别<select value={card.gender} onChange={e=>change({gender:e.target.value})}>
            {["未设定","男","女","非二元"].map(g=><option key={g}>{g}</option>)}</select></label>
          {!fate && <label>武魂<select value={card.soul || pool[0]?.id || ""} onChange={e=>change({soul:e.target.value})}>
            {pool.map(m=><option key={m.id} value={m.id}>{m.name} · {m.quality_label}</option>)}</select></label>}
          {mode!=="quick" && (Object.keys(options) as (keyof typeof options)[]).map(k=>
            (!fate && k==="omen")?null:<label key={k}>{{home:"出身",nature:"性格",goal:"志向",omen:"童年机缘"}[k]}
            <select value={card[k]} onChange={e=>change({[k]:Number(e.target.value),seed:0,choice:""})}>
              {options[k].map((v,i)=><option key={v} value={i}>{v}</option>)}</select></label>)}
        </div>
        <div className="origin-actions">
          <button onClick={()=>change({name:randomName()})}>随机姓名</button>
          <button disabled={!pool.length} onClick={()=>change({name:randomName(),nature:index(),home:index(),goal:index(),
            omen:index(),seed:0,choice:"",soul:pool[Math.floor(Math.random()*pool.length)].id})}>随机角色</button>
          {fate && <button className="library-mode" disabled={!pool.length}
            onClick={()=>{change({seed:roll(),choice:""});show(true);}}>{reveal?"重新觉醒":"触碰觉醒石"}</button>}
        </div>
        {payload && <section>
          <strong>{payload.character.name} · {payload.character.profile?.age} 岁 · {payload.current_location}</strong>
          <p>{payload.character.douluo_state.martial_souls[0].name} · 先天魂力 {payload.character.douluo_state.innate_soul_power} 级 · 20 金魂币</p>
          <p>{payload.character.profile?.background}</p>
          <button className="underline" onClick={()=>show(!preview)}>{preview?"收起序章":"试玩序章 · 不调用模型"}</button>
          {preview && <>
            <p>{payload.opening_pitch}</p>
            <div className="origin-actions">
              {(fate?["追问裂纹的来历","把异象藏在心里"]:["追上失主","先检查木牌"]).map(a=>
                <button key={a} aria-pressed={a===card.choice} onClick={()=>change({choice:a})}>{a}</button>)}
            </div>
            {card.choice && <p>{card.choice.startsWith("追")?"对方回头，指向远处亮着灯的木屋。门口站着一个与你极像的人。":"四周突然安静下来。掌心悄悄浮出一行小字，写着你出生的日期。"} 建档后将保留你的选择。</p>}
          </>}
          {ready && <label><input type="checkbox" checked={card.generate} onChange={e=>change({generate:e.target.checked})}/> 建档后调用模型续写</label>}
          <button className="library-mode" onClick={()=>void play(payload)}>{ready&&card.generate?"开启冒险":"保存角色并进入"}</button>
        </section>}
      </fieldset>}
  </>;
}

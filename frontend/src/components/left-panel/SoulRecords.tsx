import type { ReactNode } from "react";
import type { MartialSoul, RingColorDraft, SoulBoneItem, SpecialTalentItem } from "../../api/client";
import { SOUL_BONE_SLOT_META } from "./avatar";
import { ringHue, yearLabel } from "./recordUtils";

const colors = {white:"白",yellow:"黄",purple:"紫",black:"黑",red:"红",gold:"金",auto:"待定"};
const numerals = ["","I","II","III","IV","V","VI","VII","VIII","IX","X"];

export function RingSeal({index, color, age}: {index:number; color?:RingColorDraft; age:number}) {
  const hue=ringHue(color,age);
  const label="第"+index+"魂环 · "+(hue==="auto" ? "待定" : colors[hue]+"色");
  return <svg className="ring-seal" data-hue={hue} viewBox="0 0 40 40" role="img" aria-label={label}>
    <title>{label}</title>
    <circle cx="20" cy="20" r="16" fill="currentColor" fillOpacity=".09" stroke="currentColor" strokeWidth="1.8"/>
    <circle cx="20" cy="20" r="12.7" fill="none" stroke="currentColor" opacity=".62" strokeWidth=".7"/>
    <path fill="currentColor" d="M20 0l3 4-3 4-3-4zM20 32l3 4-3 4-3-4z"/>
    <text x="20" y="24.5" textAnchor="middle">{numerals[index] || index}</text>
  </svg>;
}

function Entry({line, more}: {line:ReactNode; more?:ReactNode}) {
  if (!more) return <div className="record-line">{line}</div>;
  return <details><summary className="record-line">{line}</summary>
    <div className="record-text">{more}</div>
  </details>;
}

function effect(source?:string, description?:string, name?:string) {
  if (!source && !description && !name) return null;
  return <>
    {name && <b>{name}</b>}
    {description && <p>{description}</p>}
    {source && <small>来源 · {source}</small>}
  </>;
}

export function SoulList({souls=[]}: {souls?:MartialSoul[]}) {
  return <>{souls.map((s,i)=>{
    const attributes=Array.isArray(s.attributes) ? s.attributes.join(" · ") : s.attributes;
    const traits=[s.type,attributes,s.traits,s.description].filter(Boolean);
    const rings=Array.isArray(s.rings) ? s.rings : [];
    return <section className="records" key={s.name+i}>
      <Entry line={<>
        <h4>{s.name}</h4>
        <small>{[s.quality_grade,s.quality_label,s.ringless && "无环"].filter(Boolean).join(" · ")}</small>
      </>} more={traits.length>0 && traits.map((t,j)=><p key={j}>{t}</p>)}/>
      {Array.isArray(s.innate_skills) && s.innate_skills.length>0 && <p className="record-text">{s.innate_skills.join(" · ")}</p>}
      {rings.map((r,j)=><Entry key={j} line={<>
        <RingSeal index={r.index || j+1} color={r.color} age={r.age}/>
        <span>{r.skill_name || r.source || "第"+(r.index || j+1)+"魂环"}</span>
        <small>{yearLabel(r.age)}</small>
      </>} more={effect(r.skill_name ? r.source : "",r.skill_desc)}/>)}
    </section>;
  })}</>;
}

export function BoneList({bones}: {bones?:SoulBoneItem[]}) {
  if (!bones?.length) return null;
  return <section className="records">
    <h4>魂骨</h4>
    {bones.map((bone,i)=><Entry key={i} line={<>
      <b className="slot-name">{SOUL_BONE_SLOT_META.find(m=>m.slot===bone.slot)?.short ?? bone.slot}</b>
      <span>{bone.name}</span><small>{yearLabel(bone.age)}</small>
    </>} more={effect(bone.source,bone.skill_desc,bone.skill_name)}/>)}
  </section>;
}

export function TalentList({talents}: {talents?:SpecialTalentItem[]}) {
  if (!talents?.length) return null;
  return <section className="records">
    <h4>天赋与领域</h4>
    {talents.map((t,i)=><Entry key={i} line={<>
      <span>{t.name}</span><small>{[t.category,t.grade].filter(Boolean).join(" · ")}</small>
    </>} more={effect(t.source,t.desc)}/>)}
  </section>;
}

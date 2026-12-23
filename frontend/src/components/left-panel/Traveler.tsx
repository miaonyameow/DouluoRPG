import { choosePanel } from "../../mods/panel";
import { useState } from "react";
import { getFrontendMod } from "../../mods/registry";
import { useGameFields } from "../../store/gameStore";
import { GMEditorModal } from "../modals/GMEditorModal";
import { Wardrobe } from "../pixel/wardrobe/Wardrobe";
import { DEFAULT_AVATAR_CONFIG } from "./avatar";
import { PixelCameo } from "../pixel/wardrobe/Portrait";
import { BoneList, TalentList } from "./SoulRecords";
import { urgentStates } from "./recordUtils";
import { PixelButton } from "../pixel/PixelButton";
import { Ink } from "../Ink";
import { Crest, usePreference } from "../Journal";
import type { ModWidgetProps } from "../../mods/types";
import { DouluoTrackPanel, resourceStats } from "./DouluoTrackPanel";

export function Traveler({archive, openArchive, closeSide}: {
  archive:boolean; openArchive:()=>void; closeSide:()=>void;
}) {
  const {
    saves,
    currentSaveId,
    character,
    availableMods,
    openModModal,
    runModAction,
    setDraftInput,
  } = useGameFields(
    "saves", "currentSaveId", "character", "availableMods",
    "openModModal", "runModAction", "setDraftInput",
  );
  const [editingId,setEditingId] = useState<number|null>(null);
  const {updateAvatar} = useGameFields("updateAvatar");
  const [gmOpen, setGmOpen] = useState(false);
  const [preview, setPreview] = useState("");
  const [preferred, choose] = usePreference("journal.panel."+currentSaveId);

  const currentSave = saves.find((s) => s.id === currentSaveId);
  const prof = character?.profile;
  if (!character || !currentSave) return null;
  const avatar = character.avatar_config ?? DEFAULT_AVATAR_CONFIG;
  const mods = (currentSave.enabled_mods ?? []).flatMap(id => {
    const manifest=availableMods.find(m=>m.id===id);
    if (!manifest) return [];
    const props: ModWidgetProps = {
      manifest, character, save:currentSave,
      state: character.mod_states?.[id] ?? manifest.default_state,
      onOpenModal: ()=>{closeSide(); openModModal(id)},
      onRunAction: (action, payload)=>runModAction(id,action,payload),
      onInsertInput: text=>{closeSide();setDraftInput(text)},
    };
    const definition=getFrontendMod(id);
    const journal=definition?.journal;
    return [{id, definition, props, journal}];
  });
  const {panels,automatic,selected}=choosePanel(mods,preferred);
  const hovered = mods.find(m=>m.id===preview);
  const Status=selected?.journal?.Status;
  const d=character.douluo_state;
  const {curMp,maxMp,cultPct}=resourceStats(d);
  const urgent=urgentStates(character.status_tags);
  const alerts=mods.flatMap(m=>m.journal?.alert?.(m.props.state) || []).filter(Boolean);
  const bio = [
    ["外貌",prof?.appearance], ["性格",prof?.personality], ["战斗风格",prof?.combat_style],
    ["性取向",prof?.sexual_orientation], ["背景",prof?.background],
  ].filter(([,value])=>value?.trim());
  const byline = [character.title !== d.rank_title && character.title, prof?.gender, prof?.age != null && prof.age+"岁",
    prof?.birth_year != null && "斗罗历"+prof.birth_year+"年生"].filter(Boolean).join(" · ");

  return (
    <>
    {!archive && <>
      <section className={"identity "+(selected?.journal?.icon ?? "")}>
        <button className="portrait" title="角色档案" aria-label="角色档案" onClick={openArchive}>
          <span><PixelCameo config={avatar}/></span>
          <strong>{character.name}</strong>
          <Ink name="next"/>
        </button>
        {selected && Status ? <Status {...selected.props}/> :
          <button className="rank" onClick={openArchive}>
            {character.enable_douluo ? [d.rank_title,"Lv."+d.soul_power].filter(Boolean).join(" · ") : character.title || "角色档案"}
          </button>}
        {character.enable_douluo && (!selected || selected.journal?.keepSoulPower?.(selected.props)) &&
          <div className="resources">
            {maxMp>0 && <div className="gauge">魂力<b>{curMp} / {maxMp}</b><progress value={curMp} max={maxMp}/></div>}
            {!selected && <div className="gauge">修炼<b>{cultPct}%</b><progress value={cultPct} max="100"/></div>}
          </div>}
        {character.enable_douluo && d.is_bottleneck && <small className="text-px-danger">修炼瓶颈</small>}
        {urgent.length>0 && <button className="urgent" onClick={openArchive}>{urgent.slice(0,2).join(" · ")}</button>}
      </section>
      {mods.length>0 && <section className="charms">
        {mods.map(({id,props,journal})=><button key={id} data-icon={journal?.icon}
          onPointerEnter={e=>{if(e.pointerType==="mouse") setPreview(id)}} onPointerLeave={()=>setPreview("")}
          onFocus={()=>setPreview(id)} onBlur={()=>setPreview("")}
          aria-label={journal?.label ?? props.manifest.name}
          onClick={()=>{setPreview("");props.onOpenModal()}}>
          <Crest icon={journal?.icon}/>{journal?.label ?? (props.manifest.short_name || props.manifest.name)}
          {!!journal?.alert?.(props.state) && <sup>•</sup>}
        </button>)}
        {hovered && <span role="tooltip" className="mod-preview">
          {hovered.journal?.preview(hovered.props.state) ?? hovered.props.manifest.name}
        </span>}
        {alerts.length>0 && <small role="status">{alerts.join(" · ")}</small>}
      </section>}
    </>}
    {archive &&
      <div className="folio">
        <header className="folio-person">
          <div className="medallion"><PixelCameo config={avatar}/></div>
          <div>
            <h3>{character.name}</h3>
            {byline && <p>{byline}</p>}
            {urgent.length>0 && <p className="text-px-danger">{urgent.join(" · ")}</p>}
          </div>
          <div className="folio-controls">
            <PixelButton size="sm" variant="primary" onClick={()=>setEditingId(currentSave.id)}>重新捏人</PixelButton>
            <PixelButton size="sm" variant="secondary" onClick={()=>setGmOpen(true)}>GM 编辑</PixelButton>
          </div>
        </header>
        {bio.length>0 && <details className="folio-bio">
          <summary>人物小传</summary>
          <dl>{bio.map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
        </details>}
        {character.enable_douluo && <DouluoTrackPanel state={d}/>}
        <BoneList bones={character.soul_bones}/>
        <TalentList talents={character.special_talents}/>
        {/* Third-party mods can still supply their own archive widget. */}
        {mods.map(({id, props, definition})=>{
          const Widget=definition?.LeftPanelWidget;
          return Widget ? <Widget key={id} {...props}/> : null;
        })}
        {panels.length>0 && <label className="panel-choice">侧栏角色卡
          <select className="pixel-input p-2" value={preferred==="native"||panels.some(m=>m.id===preferred)?preferred:""}
            onChange={e=>choose(e.target.value)}>
            <option value="">自动 · {automatic?.journal?.label ?? "原生"}</option>
            <option value="native">原生角色卡</option>
            {panels.map(m=><option key={m.id} value={m.id}>{m.props.manifest.short_name || m.journal?.label}</option>)}
          </select>
        </label>}
      </div>}

      {editingId===currentSave.id && <Wardrobe value={avatar}
        saveLabel="保存形象" onApply={next=>updateAvatar(currentSave.id,next)} onClose={()=>setEditingId(null)}/>}
      {gmOpen && <GMEditorModal key={currentSave.id} saveId={currentSave.id} onClose={() => setGmOpen(false)} />}
    </>
  );
}

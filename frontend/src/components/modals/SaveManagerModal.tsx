import { DestinyTree } from "./DestinyTree";
import { modelsReady } from "./creator/localDraft";
import { useCampaigns } from "./useCampaigns";
import { useEffect, useRef, useState } from "react";
import type { EraType } from "../../api/client";
import { useGameStore } from "../../store/gameStore";
import { PixelBox } from "../pixel/PixelBox";
import { Ink } from "../Ink";
import { Origins, resetOrigins } from "./creator/OriginPicker";

const ERA_LABELS: Record<EraType, string> = {
  douluo_1: "斗一 · 史莱克七怪时代",
  douluo_2: "斗二 · 绝世唐门时代",
  douluo_3: "斗三 · 龙王传说时代",
};

interface SaveManagerModalProps {
  open: boolean;
  onClose: () => void;
  onConfigure: () => void;
}

export function SaveManagerModal({ open, onClose, onConfigure }: SaveManagerModalProps) {
  const { saves, currentSaveId, character, availableMods, selectSave, createNewSave, removeSave, isStreaming, isSettling, isRollingBack, isWorldTicking, isPulsing } =
    useGameStore();

  const [generation, reset] = useState(0);
  const ready = useGameStore(s => modelsReady(s.profiles));
  const [tree, showTree] = useState(false);
  const [mode, setMode] = useState<"saves" | "wizard">("saves");

  const input = useRef<HTMLInputElement>(null);
  const { working, jobs, notice, download, upload, resume } = useCampaigns(open, isSettling, saves.length);
  const [loading,setLoading]=useState<number|null>(null);
  useEffect(() => {
    if (open) {setMode(saves.length ? "saves" : "wizard");showTree(false);}
  }, [open, saves.length]);

  if (!open) return null;
  const busy = working || loading!==null || isStreaming || isSettling || isRollingBack || isWorldTicking || isPulsing;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <PixelBox variant="gold" className={"library w-full max-h-[90dvh] flex flex-col "+(mode==="saves"?"max-w-2xl":"max-w-4xl")}>
        <header>
          <h2>{tree?"命运树":mode==="saves"?"冒险书架":"新建冒险"}</h2>
          <button disabled={busy} onClick={()=>showTree(!tree)}>{tree?(saves.length?"返回书架":"返回建卡"):"命运树"}</button>
          {!tree && (mode === "saves" || !saves.length) && <>
            <input hidden type="file" ref={input} accept=".json,application/json" onChange={event => {
              const file = event.currentTarget.files?.[0];
              event.currentTarget.value = "";
              if (file) void upload(file);
            }} />
            <button disabled={busy} onClick={() => input.current?.click()}>导入备份</button>
          </>}
          {!tree && saves.length>0 && <button className="library-mode" disabled={busy}
            onClick={()=>setMode(mode==="saves"?"wizard":"saves")}>
            {mode==="saves"?<><Ink name="plus"/>新建冒险</>:<><Ink name="back"/>书架</>}
          </button>}
          <button aria-label="关闭存档" disabled={working || loading === -1} onClick={onClose}><Ink name="x"/></button>
        </header>
        {(notice || working) && <p role="status" className="text-sm px-5 py-2">
          {working ? "正在处理存档，请稍候…" : notice}
        </p>}
        {busy && !working && !loading && <p className="text-xs text-px-gold px-5 py-2">当前操作完成后可切换存档</p>}
        <div className="overflow-y-auto p-4" key={tree?"tree":mode}>
          {tree ? <DestinyTree current={currentSaveId} disabled={busy} onBusy={v=>setLoading(v?-1:null)}
            onFork={async copy=>{
              useGameStore.setState(state=>({saves:[copy,...state.saves]}));
              await selectSave(copy.id);
              onClose();
            }}/> : <>
          {mode === "saves" && <p className="text-xs px-3 pb-3 leading-relaxed">
            每 20 回合自动备份到 data/backups，每档保留 3 份。导入会新建副本。备份含隐藏剧情，不含 API 配置。
          </p>}
          {mode === "saves" && jobs.map(job => {
            const save = saves.find(s => s.id === job.save_id);
            const label = { compact: "记忆归档", tick: "世界推演", pulse: "风闻更新", snapshot: "快照更新" }[job.stage];
            return save && <button key={job.message_id} className="library-mode p-2 mb-2 text-sm"
              disabled={busy} onClick={() => void resume(job)}>
              补办「{save.name}」第 {job.turn} 回合的{label}
            </button>;
          })}
          {mode==="saves" && saves.map(s=>{
            const current=s.id===currentSaveId && !!character;
            const mods=(s.enabled_mods??[]).map(id=>availableMods.find(m=>m.id===id)?.short_name??id);
            return <div key={s.id} className="volume" aria-current={current}>
              <button disabled={busy} onClick={async ()=>{
                if(current) {onClose();return}
                setLoading(s.id);
                try {
                  await selectSave(s.id);
                  if(useGameStore.getState().currentSaveId===s.id) onClose();
                } finally {setLoading(null)}
              }}>
                <Ink name={current?"bookmark":"book"}/>
                <span><strong>{s.name}</strong>
                  <small>{[ERA_LABELS[s.era], s.current_date, s.current_location, "第 "+s.current_turn+" 回合"].filter(Boolean).join(" · ")}</small>
                  {mods.length>0 && <small>{mods.join(" / ")}</small>}
                </span>
                <b>{loading===s.id?"载入中":current?"当前":"载入"}</b>
              </button>
              <button className="px-2 text-sm shrink-0" disabled={busy} onClick={() => void download(s.id)}
                aria-label={"导出存档 " + s.name}>导出</button>
              <button aria-label={"删除存档 "+s.name} title="删除存档" disabled={busy}
                onClick={()=>{if(window.confirm("确定永久删除存档「"+s.name+"」和全部剧情？已生成的备份文件、永久锚点和独立分支会保留。")) void removeSave(s.id)}}>
                <Ink name="trash"/>
              </button>
            </div>
          })}
          {/* TAB 2: 4-STEP CHARACTER CREATOR WIZARD */}
          {mode === "wizard" && (
            <>
              <div className="flex flex-wrap gap-2 items-center mb-2 text-xs">
                {!ready && <>
                  <span>可先建档，配置模型后再展开序幕。AI 补全需要模型。</span>
                  <button className="library-mode p-2" onClick={onConfigure}>配置模型</button>
                </>}
                <button disabled={busy} className="ml-auto underline" onClick={() => {
                  if (window.confirm("清空本浏览器的建卡草稿？已存预设不受影响。")) {
                    resetOrigins();
                    reset(n => n + 1);
                  }
                }}>清空草稿</button>
              </div>
              <Origins key={generation} ready={ready} busy={busy}
                onSubmitCreate={async payload => {
                  setLoading(-1);
                  try {
                    await createNewSave({ ...payload, auto_generate_opening: ready && payload.auto_generate_opening });
                    onClose();
                  } finally { setLoading(null); }
                }}
              />
            </>
          )}
          </>}
        </div>
      </PixelBox>
    </div>
  );
}

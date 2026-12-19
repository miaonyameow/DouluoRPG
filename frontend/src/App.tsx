import {Recovery} from "./mods/Recovery";
import { BookMark } from "./components/BookMark";
import { version } from "../package.json";
import { api } from "./api/client";
import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { CenterStage, type Reader } from "./components/center-stage/CenterStage";
import type { DrawerTab } from "./components/right-drawer/RightDrawer";
import { Ink } from "./components/Ink";
import { RightDrawer } from "./components/right-drawer/RightDrawer";
import { GenericModModal, getFrontendMod } from "./mods/registry";
import { useGameFields } from "./store/gameStore";

const SaveManagerModal = lazy(() => import("./components/modals/SaveManagerModal").then((m) => ({ default: m.SaveManagerModal })));
const DirectorModal = lazy(() => import("./components/modals/DirectorModal").then((m) => ({ default: m.DirectorModal })));
const ModManagerModal = lazy(() => import("./components/modals/ModManagerModal").then((m) => ({ default: m.ModManagerModal })));
const SettingsModal = lazy(() => import("./components/modals/SettingsModal").then((m) => ({ default: m.SettingsModal })));
const WorldbookModal = lazy(() => import("./components/modals/WorldbookModal").then((m) => ({ default: m.WorldbookModal })));
const PresetModal = lazy(() => import("./components/modals/PresetModal").then((m) => ({ default: m.PresetModal })));
const PromptPreviewModal = lazy(() => import("./components/modals/PromptPreviewModal").then((m) => ({ default: m.PromptPreviewModal })));

// Keep local drafts and tab state after the first visit.
function OnDemand({ open, children }: { open: boolean; children: React.ReactNode }) {
  const [visited, setVisited] = useState(open);
  useEffect(() => {
    if (open) setVisited(true);
  }, [open]);
  if (!open && !visited) return null;
  return (
    <Suspense fallback={open && <div role="status" className="fixed inset-0 z-50 grid place-items-center bg-black/60 text-px-gold">正在打开…</div>}>
      {children}
    </Suspense>
  );
}

export function App() {
  const {
    saves,
    currentSaveId,
    character,
    availableMods,
    activeModModalId,
    initApp, uiTheme, toggleUiTheme,
    openModModal,
    runModAction,
    updateModState,
    setDraftInput,
  } = useGameFields(
    "saves", "currentSaveId", "character", "availableMods", "activeModModalId",
    "initApp", "uiTheme", "toggleUiTheme", "openModModal", "runModAction", "updateModState", "setDraftInput",
  );
  const [worldbookModalOpen, setWorldbookModalOpen] = useState(false);
  const [presetModalOpen, setPresetModalOpen] = useState(false);
  const [promptPreviewOpen, setPromptPreviewOpen] = useState(false);
  const [directorModalOpen, setDirectorModalOpen] = useState(false);
  const [modManagerOpen, setModManagerOpen] = useState(false);
  const [modMenuOpen, setModMenuOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsInitialTab, setSettingsInitialTab] = useState<"general" | "model" | "tools">("general");
  const [saveModalOpen, setSaveModalOpen] = useState(false);
  const [serverVersion, setServerVersion] = useState("");
  const [reading, setReading] = useState(false);
  const [drawerCollapsed, setDrawerCollapsed] = useState(false);
  const [tab, setTab] = useState<DrawerTab>("overview");
  const [overlay, setOverlay] = useState(false);
  const reader = useRef<Reader>(null);
  const [narrow,setNarrow] = useState(()=>matchMedia("(max-width: 940px)").matches);
  const floating = narrow || reading;
  const active = !!currentSaveId && !!character;
  const visible = floating ? overlay : !drawerCollapsed;
  const closeSide = () => setOverlay(false);
  const showPage = (page:DrawerTab) => {
    if (floating) setOverlay(true);
    else setDrawerCollapsed(false);
    setTab(page);
  };
  useEffect(()=>{
    const query=matchMedia("(max-width: 940px)");
    const sync = () => {setNarrow(query.matches);closeSide()};
    query.addEventListener("change", sync);
    return ()=>query.removeEventListener("change", sync);
  },[]);
  useEffect(()=>{setTab("overview");closeSide();setReading(false)},[currentSaveId]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.isComposing || document.querySelector(".fixed.inset-0,.journal-shade,dialog[open]")) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase()==="k" && active) {
        e.preventDefault();
        setModMenuOpen(false);
        showPage("contents");
        requestAnimationFrame(()=>document.querySelector<HTMLInputElement>(".turn-search input")?.focus());
      }
      if (e.key!=="Escape" || modMenuOpen) return;
      if (overlay) closeSide();
      else if (tab!=="overview" && visible) setTab("overview");
      else setReading(false);
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [overlay, active, floating, tab, visible, modMenuOpen]);
  const modMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    void initApp();
    // A launcher left open during an upgrade can serve the new bundle from an older process.
    let active = true;
    void api.health().then(health=>{
      if (active && health.version) setServerVersion(health.version);
    }).catch(()=>{ /* initApp already reports connection errors. */ });
    return () => { active = false; };
  }, [initApp]);

  useEffect(() => {
    if (!modMenuOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (modMenuRef.current && !modMenuRef.current.contains(e.target as Node)) {
        setModMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setModMenuOpen(false);
    };
    window.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [modMenuOpen]);

  const openSettings = (tab: "general" | "model" | "tools" = "general") => {
    setSettingsInitialTab(tab);
    setSettingsOpen(true);
  };

  const currentSave = saves.find((s) => s.id === currentSaveId);
  const activeModalManifest = activeModModalId
    ? availableMods.find((m) => m.id === activeModModalId) ?? null
    : null;
  const ActiveSpecialModal = activeModModalId
    ? getFrontendMod(activeModModalId)?.SpecialModal ?? GenericModModal
    : null;

  const toggleSide = () => {
    if (floating) setOverlay(!overlay);
    else setDrawerCollapsed(!drawerCollapsed);
  };
  return (
    <div className={"journal-root"+(reading ? " focused" : "")}>
      <header className={"masthead"+(!active?" cover-tools":"")}>
        <h1 aria-label="斗罗手记"><BookMark/>{active && "斗罗手记"}</h1>
        {currentSave && <button className="save-switch" aria-label="存档" title="切换存档或新建冒险"
          onClick={()=>setSaveModalOpen(true)}><span>{currentSave.name}</span><Ink name="down"/></button>}
        <nav aria-label="手记工具">
          {active && <>
            <button title="回合目录  Ctrl K" aria-label="回合目录" onClick={()=>showPage("contents")}>
              <Ink name="list"/><span>目录</span>
            </button>
            <button aria-label={reading?"退出沉浸":"沉浸阅读"} title={reading?"退出沉浸":"沉浸阅读"}
              aria-pressed={reading} onClick={()=>{closeSide();setReading(!reading)}}>
              <Ink name="read"/><span>{reading?"退出":"沉浸"}</span>
            </button>
          </>}
          {active && <i/>}
          <button title={uiTheme==="bright"?"夜间手账":"浅色羊皮纸"} aria-label="切换明暗" onClick={toggleUiTheme}>
            <Ink name={uiTheme==="bright"?"moon":"sun"}/>
          </button>
          <button title="设置" aria-label="设置" onClick={()=>openSettings()}><Ink name="settings"/></button>
          <div ref={modMenuRef} className="relative">
            <button aria-expanded={modMenuOpen} aria-label="工具" title="工具" onClick={()=>setModMenuOpen(!modMenuOpen)}><Ink name="tools"/></button>
            {modMenuOpen && <div className="tool-menu" onClick={e=>{if((e.target as Element).closest("button")) setModMenuOpen(false)}}>
              <button onClick={()=>setSaveModalOpen(true)}><Ink name="save"/>存档管理</button>
              <button onClick={()=>setModManagerOpen(true)}><Ink name="spark"/>管理 MOD</button>
              <button onClick={()=>setWorldbookModalOpen(true)}><Ink name="book"/>世界书</button>
              {currentSave && <button onClick={()=>setDirectorModalOpen(true)}><Ink name="compass"/>活世界</button>}
              <hr/>
              <button onClick={()=>openSettings("model")}><Ink name="settings"/>模型配置</button>
              <button onClick={()=>setPresetModalOpen(true)}><Ink name="feather"/>写作预设</button>
              {currentSave && <button onClick={()=>setPromptPreviewOpen(true)}><Ink name="eye"/>提示词预览</button>}
            </div>}
          </div>
          {active && <button className="leaf-toggle" title={visible?"收起侧页":"打开侧页"} aria-label={visible?"收起侧页":"打开侧页"}
            aria-expanded={visible} onClick={toggleSide}><Ink name="panel"/></button>}
        </nav>
      </header>
      {currentSave && <Recovery save={currentSave} install={()=>setModManagerOpen(true)}/>}
      {serverVersion && serverVersion!==version && <div className="notice" role="alert">
        <span>界面 V{version} 与服务 V{serverVersion} 版本不同。请等当前回合结束，关闭旧服务并重新运行「一键启动」。</span>
        <button className="shrink-0" aria-label="关闭版本提示" onClick={()=>setServerVersion("")}><Ink name="x"/></button>
      </div>}
      <div className={"spread"+(!active ? " unbound" : "")+(!active||!visible||floating?" single":"")}>
        <CenterStage reader={reader} onScene={()=>showPage("scene")}
          onOpenSaves={() => setSaveModalOpen(true)} onOpenApiConfig={() => openSettings("model")}/>
        {active && <>
          {overlay && <button className="leaf-shade" onClick={closeSide} aria-label="关闭侧页"/>}
          <RightDrawer key={currentSaveId} tab={tab} show={showPage} visible={visible} floating={floating}
            closeSide={closeSide} onOpenDirector={()=>setDirectorModalOpen(true)}
            onEarlier={()=>reader.current?.loadEarlier()} onJump={id=>{reader.current?.jump(id);closeSide()}}/>
        </>}
      </div>

      <OnDemand open={directorModalOpen}>
        <DirectorModal key={currentSaveId} open={directorModalOpen} onClose={() => setDirectorModalOpen(false)} />
      </OnDemand>
      <OnDemand open={modManagerOpen}>
        <ModManagerModal open={modManagerOpen} onClose={() => setModManagerOpen(false)} />
      </OnDemand>
      <OnDemand open={worldbookModalOpen}>
        <WorldbookModal open={worldbookModalOpen} onClose={() => setWorldbookModalOpen(false)} />
      </OnDemand>
      <OnDemand open={presetModalOpen}>
        <PresetModal open={presetModalOpen} onClose={() => setPresetModalOpen(false)} />
      </OnDemand>
      <OnDemand open={promptPreviewOpen}>
        <PromptPreviewModal open={promptPreviewOpen} onClose={() => setPromptPreviewOpen(false)} />
      </OnDemand>
      <OnDemand open={settingsOpen}>
        <SettingsModal
          open={settingsOpen}
          initialTab={settingsInitialTab}
          onClose={() => setSettingsOpen(false)}
          onOpenPresets={() => setPresetModalOpen(true)}
          onOpenPromptPreview={() => setPromptPreviewOpen(true)}
        />
      </OnDemand>
      <OnDemand open={saveModalOpen}>
        <SaveManagerModal open={saveModalOpen} onConfigure={() => {setSaveModalOpen(false);openSettings("model")}} onClose={() => setSaveModalOpen(false)} />
      </OnDemand>

      {activeModModalId && activeModalManifest && ActiveSpecialModal && character && currentSave && (
        <ActiveSpecialModal
          open={true}
          onClose={() => openModModal(null)}
          manifest={activeModalManifest}
          state={character.mod_states?.[activeModModalId] ?? activeModalManifest.default_state}
          character={character}
          save={currentSave}
          onRunAction={(action, payload, reportFailure) => runModAction(activeModModalId, action, payload, reportFailure)}
          onUpdateState={(nextState) => updateModState(activeModModalId, nextState)}
          onInsertInput={(text) => setDraftInput(text)}
        />
      )}
    </div>
  );
}

export default App;

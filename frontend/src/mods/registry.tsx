import type { FrontendModDefinition, ModModalProps, ModWidgetProps } from "./types";
import { PixelBox } from "../components/pixel/PixelBox";
import { PixelButton } from "../components/pixel/PixelButton";

interface ModModule {
  default?: FrontendModDefinition;
}

// Auto-discover every `frontend/src/mods/<mod_id>/index.tsx` at build/dev time!
const discoveredModules = import.meta.glob<ModModule>("./*/index.tsx", { eager: true });

const registryMap = new Map<string, FrontendModDefinition>();

for (const mod of Object.values(discoveredModules)) {
  const def = mod?.default;
  if (def && typeof def.id === "string" && def.id.trim()) {
    registryMap.set(def.id, def);
  }
}

export function getFrontendMod(modId: string): FrontendModDefinition | undefined {
  return registryMap.get(modId);
}

export function listFrontendMods(): FrontendModDefinition[] {
  return Array.from(registryMap.values());
}

/** Fallback widget when a backend-only MOD has no custom frontend module yet */
export function GenericModLeftWidget({ manifest, state, onOpenModal }: ModWidgetProps) {
  const entries = Object.entries(state).slice(0, 4);
  return (
    <PixelBox variant="subtle" className="p-3 space-y-2 border-px-gold/60">
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="text-[10px] font-bold uppercase tracking-wide text-px-gold">
            [MOD] {manifest.short_name || manifest.id}
          </div>
          <div className="text-xs font-bold text-px-text truncate">{manifest.name}</div>
        </div>
        <PixelButton size="sm" variant="secondary" onClick={onOpenModal}>
          详情
        </PixelButton>
      </div>
      {entries.length > 0 && (
        <div className="grid grid-cols-2 gap-1 text-[11px]">
          {entries.map(([k, v]) => (
            <div key={k} className="bg-px-bg border border-px-border px-1.5 py-1 truncate">
              <span className="text-px-muted">{k}: </span>
              <span className="text-px-text font-bold">
                {typeof v === "object" ? "[对象]" : String(v)}
              </span>
            </div>
          ))}
        </div>
      )}
    </PixelBox>
  );
}

/** Fallback modal inspector when a backend-only MOD has no custom SpecialModal yet */
export function GenericModModal({ open, onClose, manifest, state }: ModModalProps) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <PixelBox variant="gold" className="w-full max-w-2xl max-h-[85vh] flex flex-col">
        <div className="flex items-center justify-between border-b-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <div>
            <h2 className="text-base font-bold text-px-gold">
              {manifest.special_ui_title || manifest.name}
            </h2>
            <p className="text-xs text-px-muted mt-0.5">{manifest.description}</p>
          </div>
          <PixelButton size="sm" variant="ghost" onClick={onClose}>
            ✕
          </PixelButton>
        </div>
        <div className="overflow-y-auto p-4">
          <pre className="bg-px-bg border border-px-border p-3 text-xs font-mono text-px-text overflow-x-auto">
            {JSON.stringify(state, null, 2)}
          </pre>
        </div>
      </PixelBox>
    </div>
  );
}

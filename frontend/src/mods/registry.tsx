import { RulesPanel } from "./RulesPanel";
import type { FrontendModDefinition, ModModalProps, ModWidgetProps } from "./types";
import { PixelBox } from "../components/pixel/PixelBox";
import { PixelButton } from "../components/pixel/PixelButton";

const registryMap = new Map<string, FrontendModDefinition>();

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
              <span className="text-px-text font-bold">{typeof v === "object" ? "[对象]" : String(v)}</span>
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
            <h2 className="text-base font-bold text-px-gold">{manifest.special_ui_title || manifest.name}</h2>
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

import * as records from "../components/left-panel/SoulRecords";
import { requestJson } from "../api/http";
import * as React from "react";
import { createPortal } from "react-dom";
import type { ModManifest } from "../api/client";

class Boundary extends React.Component<React.PropsWithChildren<{ close?: () => void }>, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <div role="alert" className="bg-px-panel p-3">
        扩展面板出现错误。{this.props.close && <button onClick={this.props.close}>关闭</button>}
      </div>
    ) : (
      this.props.children
    );
  }
}
function wrap<T extends object>(View?: React.ComponentType<T>) {
  if (!View) return;
  return (props: T) => (
    <Boundary close={(props as { onClose?: () => void }).onClose}>
      <View {...props} />
    </Boundary>
  );
}
export const interfaceErrors = new Map<string, string>();
function protect(def: FrontendModDefinition): FrontendModDefinition {
  const j = def.journal;
  function guard<A extends unknown[], B>(fn: (...args: A) => B, fallback: B) {
    return (...args: A) => {
      try {
        return fn(...args);
      } catch {
        interfaceErrors.set(def.id, "界面回调异常");
        return fallback;
      }
    };
  }
  return {
    ...def,
    slots: Object.fromEntries(Object.entries(def.slots ?? {}).map(([key, slot]) => [key, wrap(slot)])),
    SpecialModal: wrap(def.SpecialModal),
    CreatorConfigPanel: wrap(def.CreatorConfigPanel),
    LeftPanelWidget: wrap(def.LeftPanelWidget),
    getSignatureMartialSouls: def.getSignatureMartialSouls && guard(def.getSignatureMartialSouls, []),
    journal: j && {
      ...j,
      Status: wrap(j.Status),
      preview: guard(j.preview, ""),
      alert: j.alert && guard(j.alert, ""),
      keepSoulPower: j.keepSoulPower && guard(j.keepSoulPower, true),
      priority: j.priority && guard(j.priority, 0),
    },
  };
}
let generation = 0;
export async function loadInterfaces(items: ModManifest[]) {
  const current = ++generation;
  const next = new Map<string, FrontendModDefinition>();
  const styles: HTMLLinkElement[] = [];
  const errors = new Map<string, string>();
  for (const item of items) {
    if (!item.ui && !item.css) {
      const { souls = [], origins = [] } = item.options ?? {};
      if (souls.length || origins.length || item.options?.rules)
        next.set(item.id, {
          id: item.id,
          SpecialModal: item.options?.rules ? RulesPanel : undefined,
          CreatorConfigPanel: ({ onReplaceMartialSouls, onApplyTemplate }) => (
            <div className="p-2">
              <strong>{item.name}</strong>
              {souls.map((s) => (
                <button
                  type="button"
                  className="px-2"
                  key={s.name}
                  onClick={() => onReplaceMartialSouls(structuredClone([s]))}
                >
                  选用 · {s.name}
                </button>
              ))}
              {origins.map((o, i) => (
                <button type="button" className="px-2" key={i} onClick={() => onApplyTemplate?.(o)}>
                  身世 · {o.title || o.name}
                </button>
              ))}
            </div>
          ),
        });
      continue;
    }
    const base = "/api/extensions/" + item.id + "/" + item.revision + "/frontend/";
    try {
      if (item.ui) {
        const mod = await Promise.race([
          import(/* @vite-ignore */ base + "index.js"),
          new Promise<never>((_, reject) => setTimeout(() => reject(new Error("加载超时")), 8000)),
        ]);
        const def =
          typeof mod.default === "function"
            ? mod.default({
                React,
                createPortal,
                records,
                apiVersion: 1,
                manifest: item,
                query: (name: string, params: Record<string, unknown> = {}) => {
                  const search = new URLSearchParams();
                  for (const [k, v] of Object.entries(params)) if (v != null) search.set(k, String(v));
                  return requestJson(
                    base.replace("/frontend/", "/query/") + encodeURIComponent(name) + "?" + search,
                  );
                },
              })
            : mod.default;
        if (!def || def.id !== item.id) throw new Error("扩展标识不一致");
        next.set(item.id, protect(def));
      }
      if (item.css) {
        const link = document.createElement("link");
        link.rel = "stylesheet";
        link.href = base + "style.css";
        link.dataset.modTheme = item.id;
        styles.push(link);
      }
    } catch (e) {
      errors.set(item.id, String(e));
    }
  }
  if (current !== generation) return;
  registryMap.clear();
  interfaceErrors.clear();
  next.forEach((d, k) => registryMap.set(k, d));
  errors.forEach((v, k) => interfaceErrors.set(k, v));
  document.querySelectorAll("link[data-mod-theme]").forEach((x) => x.remove());
  document.head.append(...styles);
}

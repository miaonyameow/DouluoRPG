import { useState } from "react";
import type { ModModalProps } from "./types";
export type RuleSet = {
  resources: Record<string, { name: string; max: number }>;
  actions: Record<
    string,
    {
      name: string;
      stat: string;
      dc: number;
      cost: Record<string, number>;
      materials: Record<string, number>;
      award: Record<string, number>;
    }
  >;
};
export function RulesPanel({ manifest, state, onRunAction, onClose }: ModModalProps) {
  const [error, show] = useState("");
  const [busy, set] = useState(false);
  const rules = manifest.options!.rules!;
  async function run(id: string) {
    set(true);
    show("");
    try {
      await onRunAction(id, { seq: state._seq ?? 0 }, true);
    } catch (e) {
      show(String(e));
    } finally {
      set(false);
    }
  }
  const names = (d: Record<string, number>) =>
    Object.entries(d)
      .map(([k, v]) => (rules.resources[k]?.name ?? k) + " × " + v)
      .join("、");
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <section role="dialog" className="bg-px-panel p-5 w-full max-w-md max-h-[80vh] overflow-auto space-y-3">
        <button className="float-right" onClick={onClose}>
          合上
        </button>
        <h3>{manifest.name}</h3>
        {Object.entries(rules.resources).map(([k, r]) => (
          <p key={k}>
            {r.name}　{String(state[k])} / {r.max}
          </p>
        ))}
        {Object.entries(rules.actions).map(([k, a]) => (
          <div key={k} className="border p-2">
            <button className="text-px-gold" disabled={busy} onClick={() => void run(k)}>
              {a.name} · {a.stat} DC {a.dc}
            </button>
            <p>消耗　{names({ ...a.cost, ...a.materials }) || "无"}</p>
            {names(a.award) && <p>成功可得　{names(a.award)}</p>}
          </div>
        ))}
        <p aria-live="polite">{error || String(state._last ?? "")}</p>
      </section>
    </div>
  );
}

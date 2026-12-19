import type { ModManifest } from "../api/client.ts";

const format = "douluo-mods-1";
export function serializePlan(mods: ModManifest[]) {
  return JSON.stringify({ format, mods: mods.map(({ id, version }) => ({ id, version })) }, null, 2);
}
export function resolvePlan(raw: string, catalog: ModManifest[], era: string) {
  const plan = JSON.parse(raw);
  if (plan?.format !== format || !Array.isArray(plan.mods) || !plan.mods.length || plan.mods.length > 256)
    throw new Error("方案格式无效");
  const ids = new Set<string>();
  for (const item of plan.mods) {
    if (typeof item?.id !== "string" || ids.has(item.id)) throw new Error("重复或无效的扩展");
    const local = catalog.find((m) => m.id === item.id);
    if (!local || local.version !== item.version)
      throw new Error("需先安装并载入 " + item.id + " v" + item.version);
    if (local.era_scope?.length && !local.era_scope.includes(era))
      throw new Error(local.name + " 不适用于当前时代");
    ids.add(item.id);
  }
  const ordered = catalog.filter((m) => ids.has(m.id));
  const warnings = [] as string[];
  for (const mod of ordered) {
    for (const dep of Object.keys(mod.requires ?? {}))
      if (!ids.has(dep)) throw new Error(mod.name + " 缺少前置项 " + dep);
    for (const dep of mod.conflicts_with)
      if (ids.has(dep)) throw new Error(mod.name + " 与 " + dep + " 互斥");
    for (const dep of mod.soft_conflicts_with ?? [])
      if (ids.has(dep)) warnings.push(mod.name + " 可能与 " + dep + " 冲突");
  }
  return { ordered, warnings };
}
export function downloadPlan(mods: ModManifest[]) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([serializePlan(mods)], { type: "application/json" }));
  link.download = "斗罗手记-MOD方案.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

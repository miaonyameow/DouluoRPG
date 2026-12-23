import type { ApiProfileItem } from "../../../api/client.ts";

const key = "douluo.creator.v1";
export function modelsReady(profiles: ApiProfileItem[]) {
  return ["narrator", "state_clerk"].every(role => profiles.some(p =>
    (p.role === "default" || (p.role === role && p.enabled)) &&
    !!p.model_name.trim() && (p.connection?.auth==="adc" || p.has_api_key || !!p.api_key.trim())));
}

export function readDraft(): Record<string, unknown> {
  try {
    const value = JSON.parse(localStorage.getItem(key) || "{}");
    return value && typeof value === "object" && !Array.isArray(value) ? value : {};
  } catch { return {}; }
}

export function draftValue<T>(data: Record<string, unknown>, field: string, initial: T): T {
  const value = data[field];
  if (value == null || typeof value !== typeof initial || Array.isArray(value) !== Array.isArray(initial)) return initial;
  if (field === "step" && ![1,2,3,4].includes(Number(value))) return initial;
  if (field === "era" && !["douluo_1","douluo_2","douluo_3"].includes(String(value))) return initial;
  return value as T;
}

export function storeDraft(value?: object) {
  try {
    if (value) localStorage.setItem(key, JSON.stringify(value));
    else localStorage.removeItem(key);
    return true;
  } catch { return false; }
}

import type { ApiProfileItem, Connection, ModelTestResult } from "../../api/types/common.ts";

const commonModels: Record<Connection["protocol"], string[]> = {
  openai: ["gpt-4.1", "gpt-4.1-mini", "gpt-4o", "gpt-4o-mini", "deepseek-flash", "deepseek-v4-pro"],
  vertex: [
    "gemini-4-neon", "gemini-4-hydrogen", "gemini-4-carbon", "gemini-4-argon",
    "gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite",
  ],
  gemini: [
    "gemini-4-neon", "gemini-4-hydrogen", "gemini-4-carbon",
    "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite",
  ],
  anthropic: ["claude-sonnet-4-6", "claude-opus-4-6", "claude-haiku-4-5"],
};

export function formatModelTest({ protocol, model, modelVersion }: ModelTestResult) {
  const requested = protocol + " · 请求 " + model;
  if (protocol !== "gemini" && protocol !== "vertex") return requested;
  if (!modelVersion) return requested + " · 未收到 modelVersion";
  const different = model.replace(/^models\//, "") !== modelVersion.replace(/^models\//, "");
  return requested + " · 返回 modelVersion " + modelVersion + (different ? "（与请求名称不同）" : "");
}

export function modelListAccess(item: ApiProfileItem) {
  const { protocol, auth, project } = item.connection ?? {};
  const vertex = protocol === "vertex";
  const relay = vertex && (auth === "relay_key" || auth === "relay_bearer");
  const hasKey = !!item.api_key.trim() || (!!item.has_api_key && !item.clear_api_key);
  const canFetch = vertex
    ? !relay && (auth === "express" || !!project?.trim()) && (auth === "adc" || hasKey)
    : hasKey || !!item.base_url.trim();
  return { vertex, relay, canFetch };
}

export function gemini4Thinking(item: ApiProfileItem, profiles: ApiProfileItem[]) {
  // Disabled endpoints can still override the inherited model's generation settings.
  const inherited = item.role === "danmaku"
    ? profiles.find(p => p.role === "state_clerk" && p.enabled && p.model_name.trim())
    : undefined;
  const target = item.role === "default" || item.enabled
    ? item
    : inherited ?? profiles.find(p => p.role === "default");
  const protocol = target?.connection?.protocol;
  const model = target?.model_name.trim().replace(/^models\//, "").toLowerCase() ?? "";
  const isGemini4 = (protocol === "vertex" || protocol === "gemini") && model.startsWith("gemini-4-");
  return {
    isGemini4,
    supportsXHigh: isGemini4 && (model.startsWith("gemini-4-neon") || model.startsWith("gemini-4-hydrogen")),
  };
}

export function modelOptions(
  protocol: Connection["protocol"] = "openai",
  current: string,
  models: string[] = [],
) {
  const available = new Set(models.map((id) => id.trim()).filter(Boolean));
  const common = commonModels[protocol].filter((id) => !available.has(id));
  return {
    remote: [...available],
    common,
    custom: !available.has(current) && !common.includes(current),
  };
}

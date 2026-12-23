import type { ApiProfileItem, Connection } from "../../api/types/common";
import { useState, type ReactNode } from "react";
const field = "pixel-input w-full mt-0.5 px-2.5 py-1.5 text-xs";
const protocols = {
  openai: "OpenAI 兼容",
  vertex: "Google Vertex AI",
  gemini: "Gemini AI Studio",
  anthropic: "Anthropic Messages",
};
export function ConnectionFields({
  item,
  update,
  children,
}: {
  item: ApiProfileItem;
  update: (patch: Partial<ApiProfileItem>) => void;
  children: ReactNode;
}) {
  const c: Connection = item.connection ?? { protocol: "openai" };
  const change = (p: Partial<Connection>) => update({ connection: { ...c, ...p } });
  const [note, setNote] = useState("");
  const reset = (
    protocol: Connection["protocol"],
    auth: Connection["auth"] = protocol === "vertex" ? "adc" : "key",
  ) => {
    setNote("");
    update({
      connection: { protocol, auth, location: "global" },
      base_url: "",
      api_key: "",
      clear_api_key: true,
      model_name: protocol === c.protocol ? item.model_name : "",
    });
  };
  const vertex = c.protocol === "vertex";
  const relay = c.auth === "relay_key" || c.auth === "relay_bearer";
  const showKey = !vertex || !["adc", "service_account"].includes(c.auth ?? "");
  const service = c.auth === "service_account";
  async function upload(file: File) {
    try {
      if (file.size > 65536) throw Error();
      const raw = await file.text();
      const data = JSON.parse(raw);
      if (data.type !== "service_account" || !data.private_key || !data.client_email) throw Error();
      update({
        api_key: raw,
        clear_api_key: false,
        connection: { ...c, project: c.project || data.project_id || "" },
      });
      setNote("");
    } catch {
      update({ api_key: "" });
      setNote("请检查文件，须为 64 KiB 内的 Google 服务账号 JSON");
    }
  }
  const price = c.pricing ?? {};
  return (
    <>
      <label className="text-xs">
        接口协议
        <select
          className={field}
          value={c.protocol}
          onChange={(e) => reset(e.target.value as Connection["protocol"])}
        >
          {Object.entries(protocols).map(([id, title]) => (
            <option key={id} value={id}>
              {title}
            </option>
          ))}
        </select>
      </label>
      {vertex && (
        <label className="text-xs">
          鉴权方式
          <select
            className={field}
            value={c.auth}
            onChange={(e) => reset(c.protocol, e.target.value as Connection["auth"])}
          >
            <option value="adc">本机默认凭据 ADC</option>
            <option value="service_account">服务账号 JSON</option>
            <option value="key">Google Cloud API Key · 标准</option>
            <option value="express">Express Mode · API Key</option>
            <option value="relay_bearer">中转 · Bearer</option>
            <option value="relay_key">中转 · x-goog-api-key</option>
          </select>
        </label>
      )}
      {children}
      {vertex && c.auth !== "express" && (
        <>
          <label className="text-xs">
            项目 ID
            <input
              className={field}
              value={c.project ?? ""}
              onChange={(e) => change({ project: e.target.value.trim() })}
            />
          </label>
          <label className="text-xs">
            区域
            <input
              className={field}
              placeholder="global"
              value={c.location ?? "global"}
              onChange={(e) => change({ location: e.target.value.trim() })}
            />
          </label>
          {!showKey &&
            (service ? (
              <label className="text-xs sm:col-span-2">
                服务账号 JSON · {item.has_api_key && !item.clear_api_key ? "已有凭据，可留空" : "请选择文件"}
                <input
                  type="file"
                  className={field}
                  accept=".json"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) void upload(file);
                    e.target.value = "";
                  }}
                />
                {note || (item.api_key ? "已选择凭据，保存后生效。" : "")}{" "}
                私钥随配置保存在本机数据库中，请勿分享。优先使用 ADC。
              </label>
            ) : (
              <p className="text-xs sm:col-span-2">
                请先在本机运行 gcloud auth application-default login 或配置
                GOOGLE_APPLICATION_CREDENTIALS。访问令牌会自动刷新。
              </p>
            ))}
        </>
      )}
      {(!vertex || relay) && (
        <label className="text-xs sm:col-span-2">
          Base URL
          <input
            className={field}
            value={item.base_url}
            onChange={(e) => update({ base_url: e.target.value })}
            placeholder={
              relay
                ? "https://relay.example/v1"
                : c.protocol === "gemini"
                  ? "留空使用 Google 官方 v1beta"
                  : c.protocol === "anthropic"
                    ? "留空使用 Anthropic 官方地址"
                    : "https://api.deepseek.com/v1"
            }
          />
          {relay && (
            <span>
              可填服务根地址或包含 {"{model}"} 的完整路径，不含冒号后的方法。项目留空时默认使用简化路径，支持{" "}
              {"{project}"} 和 {"{location}"}。
            </span>
          )}
        </label>
      )}
      {showKey && (
        <label className="text-xs">
          API Key
          <input
            type="password"
            autoComplete="off"
            value={item.api_key}
            onChange={(e) => update({ api_key: e.target.value, clear_api_key: false })}
            placeholder={item.has_api_key && !item.clear_api_key ? "已保存，留空保留原密钥" : "填写密钥"}
            className={field}
          />
        </label>
      )}
      {item.has_api_key && !item.api_key && c.auth !== "adc" && (
        <label className="flex items-center gap-2 text-xs">
          <input
            type="checkbox"
            checked={!!item.clear_api_key}
            onChange={(e) => update({ clear_api_key: e.target.checked })}
          />
          保存时清除此角色的凭据
        </label>
      )}
      <details className="text-xs sm:col-span-2">
        <summary className="cursor-pointer text-px-gold">费用估算 · 每百万 Token 单价</summary>
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 py-2">
          <label>
            币种
            <select
              className={field}
              value={price.currency ?? "USD"}
              onChange={(e) => change({ pricing: { ...price, currency: e.target.value as "USD" | "CNY" } })}
            >
              <option>USD</option>
              <option>CNY</option>
            </select>
          </label>
          {(["input", "output", "cached", "write"] as const).map((k, i) => (
            <label key={k}>
              {["输入", "输出", "缓存读取", "缓存写入"][i]}
              <input
                type="number"
                min="0"
                step="any"
                className={field}
                value={price[k] ?? ""}
                onChange={(e) =>
                  change({
                    pricing: { ...price, [k]: e.target.value === "" ? null : Number(e.target.value) },
                  })
                }
              />
            </label>
          ))}
        </div>
        <p className="text-px-muted">
          输入与输出都填写才估算。缓存单价留空时按输入计。更换模型请核对单价，实际费用以服务商账单为准。
        </p>
      </details>
    </>
  );
}

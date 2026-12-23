import { useState } from "react";
import { api, type ModelCall } from "../../api/client";

export function ModelUsage() {
  const [calls, setCalls] = useState<ModelCall[]>([]);
  const [clients, setClients] = useState(0);
  const [error, setError] = useState("");
  const refresh = async () => {
    try {
      const data = await api.getModelUsage();
      setCalls(data.calls);
      setClients(data.clients);
      setError("");
    } catch {
      setError("暂时无法读取调用记录");
    }
  };
  const measured = calls.filter((c) => c.input_tokens != null && c.output_tokens != null);
  const sum = (field: "input_tokens" | "output_tokens") =>
    measured.reduce((n, c) => n + (c[field] ?? 0), 0).toLocaleString();
  const totals = new Map<string, number>();
  for (const c of calls)
    if (c.currency && c.estimated_cost != null)
      totals.set(c.currency, (totals.get(c.currency) ?? 0) + c.estimated_cost);
  return (
    <details
      className="p-2 border border-px-border text-xs"
      onToggle={(e) => {
        if (e.currentTarget.open) void refresh();
      }}
    >
      <summary className="cursor-pointer text-px-gold">模型调用记录与 Token 用量</summary>
      <div className="flex justify-between gap-2 my-2">
        <span>{error || `本次启动最近 ${calls.length} 次调用 · ${clients} 个客户端`}</span>
        <button type="button" onClick={refresh} className="text-px-gold">
          刷新
        </button>
      </div>
      {measured.length > 0 && (
        <p>
          已报告用量的 {measured.length} 次调用共输入 {sum("input_tokens")}，输出 {sum("output_tokens")}{" "}
          Token。
        </p>
      )}
      {totals.size > 0 && (
        <p>
          其中 {calls.filter((c) => c.estimated_cost != null).length} 次可估算 ·{" "}
          {[...totals].map(([k, v]) => k + " " + v.toFixed(6)).join(" / ")}
        </p>
      )}
      <p className="text-px-muted my-1">
        最多保留 200 条。未报告的用量显示为 —，不计入总量。耗时单位为毫秒。
      </p>
      {calls.length > 0 && (
        <div className="overflow-auto max-h-52">
          <table className="w-full whitespace-nowrap text-left">
            <thead>
              <tr>
                {[
                  "角色 / 模型",
                  "状态",
                  "首段 / 总耗时",
                  "输入 / 输出",
                  "缓存读 / 写",
                  "思考",
                  "预估费用",
                ].map((h) => (
                  <th key={h} className="pr-3">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {calls.map((c, i) => (
                <tr key={i} className="border-t border-px-border">
                  <td className="pr-3 py-1">
                    {c.role} · {c.protocol} · {c.model}
                    {c.reused ? "（复用）" : ""}
                  </td>
                  <td className="pr-3">
                    {c.status} {c.http_status || ""}
                    {c.failover_from ? " · 备用连接" : ""}
                    {c.fallback ? " · 参数重试" : ""}
                  </td>
                  <td>
                    {c.first_text_ms ?? "—"} / {c.elapsed_ms}
                  </td>
                  <td>
                    {c.input_tokens ?? "—"} / {c.output_tokens ?? "—"}
                  </td>
                  <td>
                    {c.cached_tokens ?? "—"} / {c.cache_write_tokens ?? "—"}
                  </td>
                  <td>{c.thought_tokens ?? "—"}</td>
                  <td>{c.estimated_cost != null ? c.currency + " " + c.estimated_cost.toFixed(6) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </details>
  );
}

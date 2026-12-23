import { useState, useEffect } from "react";
import type { ApiProfileItem } from "../../api/client";
import { requestJson } from "../../api/http";
import { useGameStore } from "../../store/gameStore";

type Plan = { id: number; name: string };
const path = "/api/config/model-presets";
export function ModelPlans({
  draft,
  busy,
  setBusy,
  notice,
}: {
  draft: ApiProfileItem[];
  busy: boolean;
  setBusy: (value: boolean) => void;
  notice: (msg: string) => void;
}) {
  const [plans, setPlans] = useState<Plan[]>([]);
  const [name, setName] = useState("");
  const refresh = () => requestJson<Plan[]>(path).then(setPlans);
  useEffect(() => {
    refresh().catch(() => notice("读取模型方案失败"));
  }, []);
  async function run(action: "save" | "apply" | "delete", plan?: Plan) {
    if (busy) return;
    if (action === "apply" && !confirm("应用「" + plan?.name + "」并覆盖所有角色的设置和未保存修改？"))
      return;
    if (action === "delete" && !confirm("删除方案「" + plan?.name + "」及其中的凭据副本？当前配置仍然保留。"))
      return;
    setBusy(true);
    try {
      if (action === "delete") {
        await requestJson(path + "/" + plan?.id, { method: "DELETE" });
      } else {
        const result = await requestJson<{ profiles: ApiProfileItem[] }>(
          action === "save" ? "/api/config/api-profiles" : path + "/" + plan?.id + "/apply",
          action === "save"
            ? { method: "PUT", body: JSON.stringify({ profiles: draft, save_as: name.trim() }) }
            : { method: "POST" },
        );
        useGameStore.setState({ profiles: result.profiles });
        setName("");
      }
      await refresh();
      notice(action === "save" ? "设置与方案均已保存" : action === "delete" ? "已删除方案" : "已应用方案");
    } catch (e) {
      notice(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <details className="p-2 border border-px-border text-xs">
      <summary className="cursor-pointer text-px-gold">本机模型方案 · {plans.length}</summary>
      <p className="my-2 text-px-muted">
        每个方案包含所有角色及其凭据，保存在本机数据库。清除当前密钥不会删除方案副本。请勿分享数据库。
      </p>
      <fieldset disabled={busy}>
        <div className="flex flex-wrap gap-2 items-center">
          <input
            className="pixel-input px-2 py-1"
            maxLength={48}
            value={name}
            aria-label="模型方案名称"
            placeholder="例如 日常探索"
            onChange={(e) => setName(e.target.value)}
          />
          <button
            type="button"
            className="text-px-gold disabled:opacity-40"
            disabled={!name.trim()}
            onClick={() => void run("save")}
          >
            保存设置并另存方案
          </button>
        </div>
        {plans.map((p) => (
          <div key={p.id} className="flex items-center gap-3 py-1">
            <span className="flex-1 break-all">{p.name}</span>
            <button type="button" onClick={() => void run("apply", p)}>
              应用
            </button>
            <button type="button" onClick={() => void run("delete", p)}>
              删除
            </button>
          </div>
        ))}
      </fieldset>
    </details>
  );
}

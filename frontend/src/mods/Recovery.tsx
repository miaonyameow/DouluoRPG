import { useState } from "react";
import { useGameStore } from "../store/gameStore";
import { requestJson } from "../api/http";
import type { SaveItem } from "../api/client";
export function Recovery({ save, install }: { save: SaveItem; install: () => void }) {
  const [busy, set] = useState(false);
  const missing = save.required_mods?.filter((m) => m.error) ?? [];
  if (!missing.length) return null;
  async function duplicate() {
    if (!confirm("保留原档。副本保留已发生的剧情、人物、世界书与物品，移除全部扩展状态和旧回溯点。继续？"))
      return;
    set(true);
    try {
      const copy = await requestJson<SaveItem>("/api/campaigns/" + save.id + "/core-copy", {
        method: "POST",
      });
      useGameStore.setState((s) => ({ saves: [copy, ...s.saves] }));
      await useGameStore.getState().selectSave(copy.id);
    } catch (e) {
      alert(String(e));
    } finally {
      set(false);
    }
  }
  return (
    <div className="notice flex-wrap" role="alert">
      <span>
        只读 ·{" "}
        {missing.map((m) => m.id + (m.version ? " v" + m.version : "") + "（" + m.error + "）").join("、")}
      </span>
      <button onClick={install}>安装缺失扩展</button>
      <button disabled={busy} onClick={() => void duplicate()}>
        创建本体副本
      </button>
    </div>
  );
}

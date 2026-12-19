import { useState, useEffect, useRef } from "react";
import { api } from "../api/client";
import { requestJson } from "../api/http";
import { useGameStore } from "../store/gameStore";
import { interfaceErrors, loadInterfaces } from "./registry";
import "./manager.css";
import { downloadPlan } from "./plan";

type Entry = {
  id: string;
  name: string;
  author: string;
  version: string;
  kind: string;
  revision: string;
  trusted: boolean;
  can_revert: boolean;
  cover: boolean;
  installed: boolean;
  requires: Record<string, string>;
  conflicts: string[];
};
type Status = { packages: Entry[]; errors: Record<string, string>; order: string[] };
const danger = "含可执行代码，能访问本机文件、存档和接口密钥。仅在信任作者和来源时继续。";
export function Manager() {
  const [info, setInfo] = useState<Status>({ packages: [], errors: {}, order: [] });
  const [busy, setBusy] = useState(false),
    [msg, tell] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const { availableMods, saves, currentSaveId, isStreaming, isSettling, isWorldTicking, isRollingBack } =
    useGameStore();
  const hero = useGameStore((s) => s.character);
  async function clear(mid: string) {
    if (
      !currentSaveId ||
      !confirm("清理当前角色的「" + mid + "」状态？人物、世界书和旧快照保留。") ||
      !confirm("当前进度中的专属数据将被删除。再次确认？")
    )
      return;
    try {
      await requestJson(
        "/api/saves/" +
          currentSaveId +
          "/mods/" +
          encodeURIComponent(mid) +
          "/forget?confirm=" +
          encodeURIComponent(mid),
        { method: "POST" },
      );
      await useGameStore.getState().selectSave(currentSaveId);
    } catch (e) {
      tell(String(e));
    }
  }
  const blocked = busy || isStreaming || isSettling || isWorldTicking || isRollingBack;
  const enabled = saves.find((s) => s.id === currentSaveId)?.enabled_mods ?? [];
  useEffect(() => {
    requestJson<Status>("/api/extensions")
      .then(setInfo)
      .catch((e) => tell(String(e)));
  }, []);
  async function command(op: string, file?: File, p?: Entry) {
    if (blocked) return;
    setBusy(true);
    tell("");
    const req = <T,>(path: string) =>
      requestJson<T>("/api/extensions/" + path, {
        method: "POST",
        headers: { "X-Douluo": "manage", "Content-Type": "application/zip" },
        body: file,
      });
    try {
      if (op === "folder") {
        tell((await req<{ folder: string }>(op)).folder);
        return;
      }
      if (file) {
        p = await req<Entry>("preview");
        const deps = Object.entries(p.requires)
          .map(([id, v]) => id + " ≥ " + v)
          .join("、");
        if (
          !confirm(
            [
              p.name + " v" + p.version + " · " + p.author,
              p.installed ? "更新会替换当前安装文件。" : "安装到本机，需在存档中单独启用。",
              deps && "依赖 " + deps,
              p.kind === "code" && danger,
            ]
              .filter(Boolean)
              .join("\n"),
          )
        )
          return;
      }
      if (op === "trust" && !confirm(p?.name + " · " + danger)) return;
      if (
        op === "uninstall" &&
        !confirm("从本机卸载「" + p?.name + "」？存档数据会保留。依赖它的存档需要重新安装才能正常继续。")
      )
        return;
      if (op === "revert" && !confirm("恢复上一个安装版本？不回退存档，已经升级过的存档可能只读。")) return;
      const suffix = p
        ? "?mid=" + p.id + "&revision=" + p.revision + (p.kind === "code" ? "&consent=" + p.revision : "")
        : "";
      let status = await req<Status>(op + suffix);
      let mods = await api.listMods();
      await loadInterfaces(mods);
      let failure = "";
      if (op === "install" && p && interfaceErrors.has(p.id)) {
        failure = "界面加载失败 · " + interfaceErrors.get(p.id);
        if (status.packages.some((x) => x.id === p?.id && x.can_revert)) {
          status = await req<Status>("revert" + suffix);
          mods = await api.listMods();
          await loadInterfaces(mods);
          failure += "，已恢复上一版";
        }
      }
      useGameStore.setState({ availableMods: mods, activeModModalId: null });
      setInfo(status);
      tell(
        failure ||
          (op === "uninstall"
            ? "已卸载，存档数据已保留"
            : op === "install"
              ? "安装完成，请在下方启用"
              : "扩展清单已刷新"),
      );
      const id = useGameStore.getState().currentSaveId;
      if (id) await useGameStore.getState().selectSave(id);
    } catch (e) {
      tell(String(e));
    } finally {
      setBusy(false);
    }
  }
  const errors = { ...info.errors, ...Object.fromEntries(interfaceErrors) };
  return (
    <fieldset
      className="extension-shelf"
      disabled={blocked}
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault();
        const file = e.dataTransfer.files[0];
        if (file) void command("install", file);
      }}
    >
      <div>
        <strong>本机扩展</strong>
        <span>
          已安装 {info.packages.length}　已启用 {enabled.length}　异常 {Object.keys(errors).length}
        </span>
      </div>
      <div>
        <input
          ref={input}
          hidden
          type="file"
          accept=".zip"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) void command("install", file);
            e.target.value = "";
          }}
        />
        <button className="install" onClick={() => input.current?.click()}>
          ＋ 安装 ZIP
        </button>
        <button onClick={() => void command("scan")}>重新扫描</button>
        <button onClick={() => void command("folder")}>打开目录</button>
        <span>也可将 ZIP 拖到这里</span>
        {!!enabled.length && enabled.every((id) => availableMods.some((m) => m.id === id)) && (
          <button onClick={() => downloadPlan(availableMods.filter((m) => enabled.includes(m.id)))}>
            导出启用方案
          </button>
        )}
      </div>
      <p role="status">{blocked ? "操作进行中，请稍候" : msg}</p>
      {Object.entries(errors).map(([id, e]) => (
        <p key={id} role="alert">
          {id} · {e}
        </p>
      ))}
      {!!info.packages.length && (
        <details open={!!Object.keys(errors).length}>
          <summary>安装与卸载 · 查看加载顺序</summary>
          <p>{info.order.join(" → ") || "无可用扩展"}</p>
          {info.packages.map((p) => (
            <div key={p.id}>
              {p.cover && (
                <img
                  width={48}
                  height={48}
                  alt=""
                  src={"/api/extensions/" + p.id + "/" + p.revision + "/cover.png"}
                />
              )}
              <b>{p.name}</b>
              {p.can_revert && (
                <button onClick={() => void command("revert", undefined, p)}>恢复上一版</button>
              )}
              <small>
                v{p.version} · {p.author} ·{" "}
                {p.kind === "code" ? "代码" : p.kind === "rules" ? "规则" : "内容"}
              </small>
              {!p.trusted && <button onClick={() => void command("trust", undefined, p)}>信任并载入</button>}
              <button onClick={() => void command("uninstall", undefined, p)}>卸载文件</button>
              {Object.entries(p.requires).map(([id, v]) => (
                <span key={id}>
                  依赖 {id} ≥ {v}
                </span>
              ))}
              {p.conflicts.length > 0 && <span>互斥　{p.conflicts.join("、")}</span>}
            </div>
          ))}
        </details>
      )}
      {Object.keys(hero?.mod_states ?? {})
        .filter((id) => !enabled.includes(id))
        .map((id) => (
          <button key={id} onClick={() => void clear(id)}>
            清理停用数据 · {id}
          </button>
        ))}
    </fieldset>
  );
}

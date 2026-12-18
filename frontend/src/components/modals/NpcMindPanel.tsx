import { useState } from "react";
import { api, type InsightKind, type NpcItem, type NpcMind } from "../../api/client";
import { useGameStore } from "../../store/gameStore";
import { PixelBox } from "../pixel/PixelBox";
import { PixelButton } from "../pixel/PixelButton";

const labels: Record<InsightKind, string> = {
  witnessed: "亲历", heard: "听闻", inferred: "推测", unknown: "未知",
};

export function NpcMindPanel({ npc }: { npc: NpcItem }) {
  const [mind, setMind] = useState<NpcMind>();
  const [loading, setLoading] = useState(false);
  const [kind, setKind] = useState<InsightKind>("heard");
  const [fact, setFact] = useState("");
  const [editing, setEditing] = useState(false);
  const [notice, setNotice] = useState("");
  const [changed, setChanged] = useState(false);
  const busy = useGameStore((s) => s.isStreaming || s.isSettling || s.isRollingBack || s.isWorldTicking || s.isPulsing);

  const sync = async (action: "read" | "save" | "remove", index?: number) => {
    if (loading || (action !== "read" && (!mind || busy))) return;
    setLoading(true);
    setNotice("");
    try {
      const result = action === "read" || !mind
        ? await api.getNpcMind(npc.save_id, npc.id)
        : await api.editNpcMind(npc.save_id, npc.id, {
            goal: mind.goal.trim(), steps: mind.steps, revision: mind.revision,
            kind, fact: action === "save" ? fact.trim() : "", forget: index,
          });
      setMind(result);
      setEditing(false);
      setChanged(false);
      setFact("");
      if (action !== "read") setNotice("已更新该角色的个人视角。");
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "读取或保存失败，请刷新后重试。");
    } finally {
      setLoading(false);
    }
  };

  const total = mind?.steps.reduce((n, step) => n + step.days, 0) ?? 0;
  const invalid = mind?.steps.some((s) => !s.activity.trim() || !Number.isInteger(s.days) || s.days < 1 || s.days > 365);
  return (
    <PixelBox variant="subtle" className="p-3 text-xs space-y-2">
      <div className="flex justify-between items-center gap-2">
        <strong className="text-px-gold">个人认知与日程</strong>
        <PixelButton size="sm" variant="secondary" disabled={loading} onClick={() => {
          if (mind) { setMind(undefined); setNotice(""); }
          else void sync("read");
        }}>
          {loading ? "处理中…" : mind ? "收起" : "GM 查看 · 含剧透"}
        </PixelButton>
      </div>
      {notice && <div role="status" className="text-px-gold">{notice}</div>}
      {mind && (
        <>
          <div className="text-px-text leading-relaxed break-words">{mind.goal || "尚未记录个人目标"}</div>
          {total > 0 && (
            <div className="space-y-1">
              <div className="flex justify-between text-px-muted">
                <span>{npc.life_status !== "alive" ? "日程暂停" : mind.elapsed >= total ? "日程已完成" : "日程进度"}</span>
                <span>{changed ? "保存后重新计时" : mind.elapsed + " / " + total + " 天"}</span>
              </div>
              <div className="h-1.5 bg-px-bg">
                <div className="h-full bg-px-gold" style={{ width: (changed ? 0 : Math.min(100, 100 * mind.elapsed / total)) + "%" }} />
              </div>
              {mind.steps.map((step, i) => {
                const start = mind.steps.slice(0, i).reduce((n, s) => n + s.days, 0);
                const elapsed = changed ? 0 : mind.elapsed;
                const active = elapsed >= start && elapsed < start + step.days;
                return <div key={i} className={active ? "text-px-gold" : "text-px-muted"}>
                  {active ? "▶ " : elapsed >= start + step.days ? "✓ " : "· "}{step.activity} · {step.days} 天
                </div>;
              })}
            </div>
          )}
          {mind.ties.map((tie) => (
            <div key={tie.target} className="text-px-text">{npc.name} → {tie.target} · {tie.relation} {tie.note}</div>
          ))}
          <div className="flex items-center justify-between border-t border-px-border pt-2">
            <span className="font-bold text-px-gold">认知记录 ({mind.knowledge.length})</span>
            {!editing && <PixelButton size="sm" variant="ghost" disabled={loading || busy}
              onClick={() => { setEditing(true); setNotice(""); }}>修订认知与日程</PixelButton>}
          </div>
          {!mind.knowledge.length && <p className="text-px-muted">没有可核实的见闻，不默认知晓主角的经历。</p>}
          <div className="max-h-60 overflow-y-auto space-y-2">
            {mind.knowledge.map((k, i) => (
              <div key={i} className="bg-px-bg p-2 space-y-1 break-words">
                <div className="flex justify-between gap-2 text-px-muted">
                  <span><strong className="text-px-gold">{labels[k.kind]}</strong> · #{k.turn} · {k.date}</span>
                  {editing && <button className="text-px-danger" disabled={loading || busy || changed || !!fact}
                    onClick={() => { if (window.confirm("移除此条认知记录？")) void sync("remove", i); }}>移除</button>}
                </div>
                <div className="text-px-text">{k.fact}</div>
                <p className="text-px-muted">依据 · {k.source}</p>
              </div>
            ))}
          </div>
          {editing && (
            <fieldset className="space-y-2" disabled={loading || busy}>
              <label className="text-px-muted block">个人目标
                <input className="pixel-input w-full p-1.5 mt-1" maxLength={120} value={mind.goal}
                  onChange={(e) => { setChanged(true); setMind({ ...mind, goal: e.target.value }); }} />
              </label>
              {mind.steps.map((step, i) => {
                const update = (next: typeof step) => {
                  setMind({ ...mind, steps: mind.steps.map((s, j) => i === j ? next : s) });
                  setChanged(true);
                };
                return (
                  <div key={i} className="flex gap-1 items-center">
                    <input aria-label={"日程 " + (i+1)} className="pixel-input min-w-0 flex-1 p-1.5" placeholder="行动内容"
                      maxLength={80} value={step.activity} onChange={(e) => update({ ...step, activity: e.target.value })} />
                    <input aria-label={"持续天数 " + (i+1)} className="pixel-input w-16 p-1.5" type="number" min={1} max={365}
                      value={step.days || ""} onChange={(e) => update({ ...step, days: Number(e.target.value) })} />
                    天
                    <button className="text-px-danger px-1" onClick={() => {
                      setMind({ ...mind, steps: mind.steps.filter((_, j) => j !== i) }); setChanged(true);
                    }}>删除</button>
                  </div>
                );
              })}
              {mind.steps.length < 6 && <button className="text-px-gold" onClick={() => {
                setChanged(true); setMind({ ...mind, steps: [...mind.steps, { activity: "", days: 1 }] });
              }}>+ 添加日程</button>}
              <div className="flex gap-1">
                <select className="pixel-input p-1" aria-label="认知类型" value={kind} onChange={(e) => setKind(e.target.value as InsightKind)}>
                  {Object.entries(labels).map(([k, name]) => <option key={k} value={k}>{name}</option>)}
                </select>
                <input className="pixel-input p-1.5 flex-1 min-w-0" placeholder="新增事实，或输入原文修订认知类型"
                  maxLength={180} value={fact} onChange={(e) => setFact(e.target.value)} />
              </div>
              <div className="flex justify-end gap-2">
                <PixelButton size="sm" variant="ghost" onClick={() => void sync("read")}>放弃并刷新</PixelButton>
                <PixelButton size="sm" variant="primary" disabled={invalid || (!changed && !fact.trim())}
                  onClick={() => void sync("save")}>保存修订</PixelButton>
              </div>
            </fieldset>
          )}
        </>
      )}
    </PixelBox>
  );
}

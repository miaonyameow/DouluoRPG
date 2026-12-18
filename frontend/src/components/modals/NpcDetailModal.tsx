import { NpcMindPanel } from "./NpcMindPanel";
import type { NpcItem } from "../../api/client";
import { PixelBox } from "../pixel/PixelBox";
import { PixelButton } from "../pixel/PixelButton";
import { Ink } from "../Ink";

interface NpcDetailModalProps {
  npc: NpcItem | null;
  onClose: () => void;
  onToggleFavorite?: (npc: NpcItem) => void;
}

const LIFE_STATUS_MAP: Record<string, { label: string; cls: string }> = {
  alive: { label: "存活", cls: "bg-px-ok/20 text-px-ok border border-px-ok" },
  injured: { label: "重伤", cls: "bg-px-gold/10 text-px-gold border border-px-gold/40" },
  missing: { label: "失踪", cls: "bg-px-accent/10 text-px-accent border border-px-accent/40" },
  dead: { label: "已故", cls: "bg-px-danger/20 text-px-danger border border-px-danger" },
};

export function NpcDetailModal({ npc, onClose, onToggleFavorite }: NpcDetailModalProps) {
  if (!npc) return null;

  const affPct = Math.max(0, Math.min(100, Math.round(((npc.affinity + 100) / 200) * 100)));
  const statusMeta = LIFE_STATUS_MAP[npc.life_status] ?? {
    label: npc.life_status,
    cls: "bg-px-panel-alt text-px-text",
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
      <PixelBox variant="gold" className="w-full max-w-lg max-h-[85vh] flex flex-col">
        <div className="flex items-center justify-between border-b-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-11 h-11 shrink-0 bg-px-bg border-2 border-px-gold flex items-center justify-center text-px-gold">
              <Ink name="user"/>
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h2 className="text-base font-bold text-px-gold truncate">{npc.name}</h2>
                <span className={`px-1.5 py-0.5 text-xs font-bold ${statusMeta.cls}`}>
                  {statusMeta.label}
                </span>
              </div>
              <div className="text-xs text-px-muted truncate mt-0.5">
                {npc.identity || "身份未知"} {npc.power_desc ? `· ${npc.power_desc}` : ""}
              </div>
            </div>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            {onToggleFavorite && (
              <PixelButton
                size="sm"
                variant={npc.is_favorite ? "primary" : "secondary"}
                onClick={() => onToggleFavorite(npc)}
              >
                {npc.is_favorite ? "★ 已关注" : "☆ 特别关注"}
              </PixelButton>
            )}
            <PixelButton size="sm" variant="ghost" onClick={onClose}>
              ✕
            </PixelButton>
          </div>
        </div>

        <div className="overflow-y-auto p-4 space-y-3 text-sm">
          {/* Live Whereabouts Box */}
          {(npc.current_location || npc.current_activity) && (
            <PixelBox variant="parchment" className="p-3 space-y-1.5 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-bold text-sm text-px-gold">📍 实时行踪</span>
                {npc.activity_updated_at && (
                  <span className="text-px-muted">更新于 {npc.activity_updated_at}</span>
                )}
              </div>
              <div>
                <span className="font-bold text-px-accent">当前位置：</span>
                <span className="font-bold text-px-text">{npc.current_location || "未知"}</span>
              </div>
              {npc.current_activity && (
                <div className="leading-relaxed text-px-text">
                  <span className="font-bold text-px-ok">正在进行：</span>
                  {npc.current_activity}
                </div>
              )}
            </PixelBox>
          )}

          {/* Affinity & Relationship */}
          <PixelBox variant="subtle" className="p-3 space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-px-muted">
                关系定位：<strong className="text-px-text">{npc.relationship || "初识"}</strong>
              </span>
              <span className={npc.affinity >= 0 ? "text-px-ok font-bold" : "text-px-danger font-bold"}>
                好感度 {npc.affinity > 0 ? `+${npc.affinity}` : npc.affinity} / 100
              </span>
            </div>
            <div className="h-3 bg-px-bg border border-px-border">
              <div
                className={`h-full transition-all ${npc.affinity >= 0 ? "bg-px-ok" : "bg-px-danger"}`}
                style={{ width: `${affPct}%` }}
              />
            </div>
            {npc.affinity_monologue && (
              <div className="pt-1.5 text-px-text italic leading-relaxed border-t border-px-border/40">
                内心独白：“{npc.affinity_monologue}”
              </div>
            )}
          </PixelBox>

          {npc.personality_anchor && (
            <PixelBox variant="subtle" className="p-3 space-y-1 text-xs">
              <div className="font-bold text-px-gold">人格锚点</div>
              <div className="text-px-text leading-relaxed">{npc.personality_anchor}</div>
            </PixelBox>
          )}

          {npc.appearance_state && (
            <PixelBox variant="subtle" className="p-3 space-y-1 text-xs">
              <div className="font-bold text-px-gold">外貌与近况</div>
              <div className="text-px-text leading-relaxed">{npc.appearance_state}</div>
            </PixelBox>
          )}

          <NpcMindPanel key={npc.id} npc={npc} />

          {npc.relations && npc.relations.length > 0 && (
            <PixelBox variant="subtle" className="p-3 space-y-1.5 text-xs">
              <div className="font-bold text-px-gold">人际关系网</div>
              <div className="space-y-1">
                {npc.relations.map((rel, idx) => (
                  <div key={idx} className="bg-px-bg border border-px-border px-2.5 py-1.5 text-px-text">
                    {String(rel.target ?? rel.name ?? "未知对象")}
                    {rel.relation ? ` — [${String(rel.relation)}]` : ""}
                    {rel.note ? `：${String(rel.note)}` : ""}
                  </div>
                ))}
              </div>
            </PixelBox>
          )}

          {npc.notes && (
            <PixelBox variant="subtle" className="p-3 space-y-1 text-xs">
              <div className="font-bold text-px-gold">情报备注与幕后动向</div>
              <div className="text-px-muted whitespace-pre-wrap leading-relaxed">{npc.notes}</div>
            </PixelBox>
          )}
        </div>

        <div className="flex justify-end border-t-2 border-px-border px-4 py-2.5 bg-px-panel-alt">
          <PixelButton variant="secondary" onClick={onClose}>
            关闭
          </PixelButton>
        </div>
      </PixelBox>
    </div>
  );
}

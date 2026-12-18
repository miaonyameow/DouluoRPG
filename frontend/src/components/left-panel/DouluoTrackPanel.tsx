import type { DouluoState } from "../../api/client";
import { SoulList } from "./SoulRecords";

import { computeTieredMaxMp } from "../../rules/soulPower.ts";
export { computeTieredMaxMp };

interface DouluoTrackPanelProps {
  state: DouluoState;
}

export function resourceStats(state: DouluoState) {
  const computedMaxMp = computeTieredMaxMp(state.soul_power);
  const maxMp =
    state.soul_power <= 0
      ? 0
      : state.max_mp != null && state.max_mp > 24
        ? state.max_mp
        : computedMaxMp;
  const curMp = maxMp === 0 ? 0 : Math.min(maxMp, state.current_mp ?? maxMp);
  const mpPct = maxMp > 0 ? Math.max(0, Math.min(100, Math.round((curMp / maxMp) * 100))) : 0;
  const cultPct = Math.max(0, Math.min(100, state.cultivation_progress ?? 0));
  return { maxMp, curMp, mpPct, cultPct };
}

export function DouluoTrackPanel({state}: DouluoTrackPanelProps) {
  const {maxMp,curMp,cultPct}=resourceStats(state);
  return <>
    <section className="folio-rank">
      <div>
        <strong>{state.rank_title} · Lv.{state.soul_power}</strong>
        {state.innate_soul_power != null && <span>先天 {state.innate_soul_power} 级</span>}
        {state.is_bottleneck && <span className="text-px-danger">修炼瓶颈</span>}
        {!!state.overflow_progress && <span>暂存 +{state.overflow_progress}%</span>}
      </div>
      {maxMp>0 && <div className="gauge">魂力<b>{curMp} / {maxMp}</b><progress value={curMp} max={maxMp}/></div>}
      <div className="gauge">修炼<b>{cultPct}%</b><progress value={cultPct} max="100"/></div>
    </section>
    <SoulList souls={state.martial_souls}/>
  </>;
}

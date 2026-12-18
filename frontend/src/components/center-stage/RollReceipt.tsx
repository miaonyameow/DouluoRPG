import {useSyncExternalStore} from "react";
import {modes,visibleRoll,type Mode} from "./rollDisplay";

const key="douluo.dice.display";
let mode:Mode="透明";
try{ mode=modes.find(m=>m===localStorage.getItem(key))??mode }catch{ /* optional */ }
function listen(fn:()=>void){
  window.addEventListener(key,fn);
  return ()=>window.removeEventListener(key,fn);
}
export function useMode(){return useSyncExternalStore(listen,()=>mode)}
export function changeMode(next:Mode){
  mode=next;
  try{ localStorage.setItem(key,next) }catch{ /* use session choice */ }
  window.dispatchEvent(new Event(key));
}

export function DiceBanner({line}:{line:string}){
  const roll=visibleRoll(line,useMode());
  return roll ? <aside className="ink-roll"><span aria-hidden="true">⚄</span>{roll}</aside> : null;
}

export function RollReceipt({lines}:{lines:string[]}){
  const rest=lines.filter(l=>!l.startsWith("天命骰 · "));
  return <>
    {!!rest.length && <details className="turn-receipt">
      <summary>回合札记 · {rest.length} 项变化　{rest[0]}</summary>
      <ul>{rest.map((line,i)=><li key={i}>{line}</li>)}</ul>
    </details>}
  </>;
}

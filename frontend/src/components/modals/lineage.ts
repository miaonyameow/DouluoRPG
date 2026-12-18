import type { Anchor, Destiny, WorldLine } from "../../api/endpoints/destiny.ts";

type Entry = {depth:number} & ({type:"save"; data:WorldLine} | {type:"anchor"; data:Anchor});

// Roots include anchors whose original adventure has since been deleted.
export function lineage({paths,anchors}: Destiny) {
  const result:Entry[] = [];
  const children = new Map<string,Entry[]>();
  const add=(parent:string, entry:Entry)=>{
    if (!children.has(parent)) children.set(parent,[]);
    children.get(parent)!.push(entry);
  };
  for (const p of paths) add(p.anchor_id ? "anchor"+p.anchor_id : "root",{depth:0,type:"save",data:p});
  for (const a of anchors) add(a.source_id ? "save"+a.source_id : "root",{depth:0,type:"anchor",data:a});
  const stack=[...(children.get("root")??[])].reverse();
  while (stack.length) {
    const entry=stack.pop()!;
    result.push(entry);
    const next=children.get(entry.type+entry.data.id)??[];
    for(let i=next.length-1;i>=0;i--) stack.push({...next[i],depth:entry.depth+1});
  }
  return result;
}

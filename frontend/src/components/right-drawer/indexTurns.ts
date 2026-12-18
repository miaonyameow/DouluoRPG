import type { MessageItem } from "../../api/client";

export function indexTurns(messages: Pick<MessageItem,"role"|"content"|"turn_index"|"id">[], search:string) {
  const query=search.trim().toLowerCase();
  const exact=/^#?\d+$/.test(query) ? Number(query.replace("#","")) : null;
  const actions=new Map(messages.filter(m=>m.role==="user").map(m=>[m.turn_index,m.content]));
  return messages.flatMap(m=>{
    if (m.role!=="assistant" || (exact!==null && m.turn_index!==exact)) return [];
    const action=actions.get(m.turn_index);
    const term=exact===null?query:"";
    const source=action?.toLowerCase().includes(term) ? action : m.content;
    const pos=source.toLowerCase().indexOf(term);
    if (pos<0) return [];
    const start=Math.max(0,pos-12);
    return [{id:m.id,turn:m.turn_index,excerpt:(start?"…":"")+source.slice(start,start+64).trim().replace(/\s+/g," ")}];
  }).reverse();
}

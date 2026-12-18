import type { MemoryItem, SaveItem } from "../../api/client.ts";

export function recap(save: SaveItem, memories: MemoryItem[]) {
  const visible = memories.filter(m => m.memory_type!=="HEM" && m.end_turn<=save.current_turn &&
    !m.event?.known_by?.length).sort((a,b)=>b.end_turn-a.end_turn);
  return {
    recent:visible.filter(m=>!m.event?.pending).slice(0,3),
    pending:visible.filter(m=>m.event?.pending).slice(0,3),
    tasks:save.quests.filter(q=>q.status==="active").slice(0,3),
  };
}

export function excerpt(text:string,selected:string) {
  const clean=selected.trim();
  return clean && text.includes(clean) ? clean.slice(0,1000) : text.slice(0,120);
}

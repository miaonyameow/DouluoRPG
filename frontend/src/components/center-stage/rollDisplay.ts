export const modes = ["透明","沉浸","小说"] as const;
export type Mode = typeof modes[number];
export function visibleRoll(line:string, mode:Mode){
  if(!line.startsWith("天命骰 · ") || mode==="小说") return "";
  return mode==="透明" ? line : "天命骰 · "+line.split(" · ").at(-1);
}

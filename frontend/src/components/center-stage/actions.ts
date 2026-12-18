export const actions = ["静心修炼","扎营休息","观察周围","打听风闻","整理行囊","向同伴询问近况"];
export const pacing = {
  正常:"", 慢镜头:"放慢节奏，只描写此刻的动作、感官与对话，不主动跳时。",
  推进:"在本回合推进当前目标一步，呈现可行动的新信息。",
  蒙太奇:"用蒙太奇略过重复过程，在首个重要选择或约定前停下。",
  只看结果:"简洁概括可见结果、代价及下一步，避免铺陈。",
};
export function directive(tempo: keyof typeof pacing, extra: string, skip: boolean, text: string) {
  const fast = "玩家选择快进至「"+text+"」。简短过渡，切入目标场景。若有更早的约定、危机或选择，先停下请玩家决定。";
  return [skip ? fast : pacing[tempo],extra.trim()].filter(Boolean).join("\n").slice(0,500);
}

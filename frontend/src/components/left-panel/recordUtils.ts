import type { RingColor, RingColorDraft } from "../../api/client";

export function urgentStates(tags: string[] = []) {
  // Free-form story notes can mention another person's injury or an old condition.
  return [...new Set(tags.filter(t =>
    /^(?:自身[·：:]|当前[·：:]?)?(?:(?:魂力|精神力|体力|魔力)?透支|重伤|中毒|昏迷|濒死|虚弱|失控边缘)(?:中|[（(·：:].*)?$/.test(t)
    && !/已愈|解除|康复|恢复|痊愈|免疫|已解|结束/.test(t)
  ))];
}

export function ringColorFromAge(age: number): RingColor {
  if (age < 100) return "white";
  if (age < 1000) return "yellow";
  if (age < 10000) return "purple";
  if (age < 100000) return "black";
  if (age < 1000000) return "red";
  return "gold";
}

export function ringHue(color: RingColorDraft | undefined, age: number): RingColorDraft {
  if (color && color !== "auto") return color;
  return age > 0 ? ringColorFromAge(age) : "auto";
}

export function yearLabel(age: number) {
  if (!Number.isFinite(age) || age <= 0) return "";
  return age % 10000 === 0 ? age / 10000 + "万年" : age.toLocaleString("zh-CN") + " 年";
}

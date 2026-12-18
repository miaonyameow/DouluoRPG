export const templateKey = "douluo.week";
const defaultPlan = "修课技修体修休";

export function restored() {
  try {
    const week = localStorage.getItem(templateKey);
    if (week && /^[修体技课休]{7}$/.test(week)) return week;
  } catch {
    // Storage can be unavailable in private browsing.
  }
  return defaultPlan;
}

export function planCommand(days: number, week: string) {
  return "【生活计划】｜" + days + "｜" + week;
}

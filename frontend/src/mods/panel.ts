import type { FrontendModDefinition, ModWidgetProps } from "./types";

type Candidate = {
  id: string;
  journal: FrontendModDefinition["journal"];
  props: ModWidgetProps;
};

export function choosePanel<T extends Candidate>(mods: T[], preference: string) {
  const panels = mods.filter(m => m.journal?.Status);
  const score = (m: T) => m.journal?.priority?.(m.props) ?? 0;
  panels.sort((a, b) => score(b) - score(a) || a.id.localeCompare(b.id));
  const automatic = panels.find(m => score(m) > 0);
  const selected = preference === "native" ? undefined : panels.find(m => m.id === preference) ?? automatic;
  return { panels, automatic, selected };
}

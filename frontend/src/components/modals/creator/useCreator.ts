import { useCharacterDraft } from "./useCharacterDraft.ts";
import type { CharacterCreatorWizardProps } from "./payload.ts";
import { useCreatorPresets } from "./useCreatorPresets.ts";
import { useSoulEditor } from "./useSoulEditor.ts";
import { profileActions } from "./profileActions.ts";
import { eraActions } from "./eraActions.ts";
import { openingActions } from "./openingActions.ts";

export function useCreator({ onSubmitCreate }: CharacterCreatorWizardProps) {
  const draft = useCharacterDraft();
  const presets = useCreatorPresets(draft);
  const souls = useSoulEditor(draft);
  return {
    ...draft,
    ...presets,
    ...souls,
    ...profileActions(draft),
    ...eraActions(draft),
    ...openingActions(draft, onSubmitCreate),
  };
}

export type CreatorModel = ReturnType<typeof useCreator>;

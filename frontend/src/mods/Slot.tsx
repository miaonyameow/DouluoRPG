import { useGameFields } from "../store/gameStore";
import { getFrontendMod } from "./registry";
import type { ModSlot } from "./types";

export function Slot({ name }: { name: ModSlot }) {
  const { character, currentSaveId, saves, availableMods, runModAction, openModModal, setDraftInput } =
    useGameFields(
      "character",
      "currentSaveId",
      "saves",
      "availableMods",
      "runModAction",
      "openModModal",
      "setDraftInput",
    );
  const save = saves.find((s) => s.id === currentSaveId);
  if (!save || !character) return null;
  return (
    <>
      {availableMods.map((m) => {
        const View = getFrontendMod(m.id)?.slots?.[name];
        if (!View || !save.enabled_mods?.includes(m.id)) return null;
        return (
          <View
            key={m.id + m.revision}
            save={save}
            character={character}
            manifest={m}
            state={character.mod_states?.[m.id] ?? m.default_state}
            onInsertInput={setDraftInput}
            onOpenModal={() => openModModal(m.id)}
            onRunAction={(action, args) => runModAction(m.id, action, args)}
          />
        );
      })}
    </>
  );
}

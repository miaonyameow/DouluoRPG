import { create } from "zustand";

// One runtime per game store. A reload invalidates reads, but only switching
// saves invalidates in-flight actions (settlement can reload its own save).
export function createSaveSession() {
  const narration = create(() => ({ streamingText: "", streamStatus: "", streamTurn: 1 }));
  let generation = 0;
  return {
    narration,
    selection: 0,
    directorRefresh: 0,
    controller: null as AbortController | null,
    track() {
      const started = generation;
      return () => generation === started;
    },
    end() {
      generation++;
      this.controller?.abort();
      this.controller = null;
      narration.setState(narration.getInitialState());
      return {
        isStreaming: false, isSettling: false, isRollingBack: false, isWorldTicking: false,
        isPulsing: false, danmakuLoadingIds: {}, loadingOlder: false, isLoading: false,
        draftInput: "", activeModModalId: null, hasOlder: false,
      };
    },
  };
}

export type SaveSession = ReturnType<typeof createSaveSession>;

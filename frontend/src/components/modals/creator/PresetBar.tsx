import { PixelButton } from "../../pixel/PixelButton";
import { ERA_META } from "./rules.ts";
import type { CreatorModel } from "./useCreator.ts";

export function PresetBar({ model }: { model: CreatorModel }) {
  const {
    creatorPresets, presetPanelOpen, setPresetPanelOpen, presetNameInput, setPresetNameInput,
    presetSaving, presetNotice, setPresetNotice, refreshCreatorPresets, handleSaveCreatorPreset,
    handleApplyCreatorPreset, handleDeleteCreatorPreset,
  } = model;

  return (
    <details className="templates space-y-2">
      <summary>建卡预设</summary>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5 flex-1 min-w-[220px]">

          <input
            type="text"
            value={presetNameInput}
            onChange={(e) => setPresetNameInput(e.target.value)}
            placeholder="预设名（同名将覆盖）"
            className="pixel-input flex-1 min-w-[160px] px-2 py-1 text-xs"
          />
          <PixelButton
            type="button"
            size="sm"
            variant="secondary"
            disabled={presetSaving}
            onClick={() => void handleSaveCreatorPreset()}
          >
            {presetSaving ? "保存中..." : "保存预设"}
          </PixelButton>
        </div>
        <PixelButton
          type="button"
          size="sm"
          variant={presetPanelOpen ? "primary" : "ghost"}
          onClick={() => {
            const next = !presetPanelOpen;
            setPresetPanelOpen(next);
            if (next) void refreshCreatorPresets();
          }}
        >
          {presetPanelOpen ? "▴ 收起预设库" : `载入预设 (${creatorPresets.length})`}
        </PixelButton>
      </div>

      {presetNotice && (
        <div className="px-2 py-1 bg-px-bg border border-px-gold/60 text-[11px] text-px-gold font-bold flex items-center justify-between gap-2">
          <span>{presetNotice}</span>
          <button
            type="button"
            onClick={() => setPresetNotice(null)}
            className="text-px-muted hover:text-px-text"
          >
            ✕
          </button>
        </div>
      )}

      {presetPanelOpen && (
        <div className="pt-1.5 border-t border-px-border space-y-1.5">
          {creatorPresets.length === 0 ? (
            <div className="text-[11px] text-px-muted py-1">
              暂无预设
            </div>
          ) : (
            <div className="max-h-48 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 gap-1.5 pr-1">
              {creatorPresets.map((pr) => (
                <div
                  key={pr.id}
                  className="p-2 bg-px-bg border border-px-border flex items-start justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="font-bold text-px-text truncate">{pr.name}</div>
                    <div className="text-[10px] text-px-muted truncate mt-0.5">
                      {ERA_META[pr.era]?.label.split("（")[0] ?? pr.era}
                      {pr.summary ? ` · ${pr.summary}` : ""}
                    </div>
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      onClick={() => handleApplyCreatorPreset(pr)}
                      className="px-1.5 py-0.5 bg-px-gold/10 text-px-gold font-bold text-[10px]"
                    >
                      载入
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDeleteCreatorPreset(pr)}
                      className="px-1.5 py-0.5 border border-px-danger/70 text-px-danger hover:bg-px-danger hover:text-white text-[10px]"
                    >
                      删除
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </details>
  );
}

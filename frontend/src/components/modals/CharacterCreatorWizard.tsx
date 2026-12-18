import { useLayoutEffect, useRef } from "react";
import { PixelButton } from "../pixel/PixelButton";
import type { CharacterCreatorWizardProps } from "./creator/payload.ts";
import { useCreator } from "./creator/useCreator.ts";
import { PresetBar } from "./creator/PresetBar";
import { EraStep } from "./creator/EraStep";
import { ProfileStep } from "./creator/ProfileStep";
import { MartialSoulStep } from "./creator/MartialSoulStep";
import { OpeningStep } from "./creator/OpeningStep";

export function CharacterCreatorWizard(props: CharacterCreatorWizardProps) {
  const model = useCreator(props);
  const { step, setStep, creating, handleFinalSubmit } = model;
  const wizard=useRef<HTMLDivElement>(null);
  useLayoutEffect(()=>{
    const scroller=wizard.current?.parentElement;
    if (scroller) scroller.scrollTop=0;
  },[step]);

  return (
    <div ref={wizard} className="creation space-y-4 text-xs">
      {/* Stepper Header */}
      <div className="creator-steps grid grid-cols-4 gap-1.5">
        {(
          [
            [1, "Ⅰ 时代"],
            [2, "Ⅱ 档案"],
            [3, "Ⅲ 武魂"],
            [4, "Ⅳ 开篇"],
          ] as const
        ).map(([idx, label]) => (
          <button
            key={idx}
            type="button"
            aria-current={step===idx?"step":undefined} onClick={() => setStep(idx)}
            className={`py-2 px-2 border-2 font-bold text-center transition-colors ${
              step === idx
                ? "border-px-gold bg-px-panel-alt text-px-gold"
                : step > idx
                  ? "border-px-ok/40 bg-px-ok/10 text-px-ok"
                  : "border-px-border bg-px-bg text-px-muted hover:text-px-text"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="text-px-muted">{model.storageFailed ? "浏览器无法保存草稿，请手动保存预设。" : "草稿自动保存在本浏览器"}</div>
      <PresetBar model={model} />
      {step === 1 && <EraStep model={model} />}
      {step === 2 && <ProfileStep model={model} />}
      {step === 3 && <MartialSoulStep model={model} />}
      {step === 4 && <OpeningStep model={model} />}

      {/* Footer Navigation */}
      <div className="wizard-nav flex items-center justify-between">
        <div>
          {step > 1 && (
            <PixelButton type="button" variant="secondary" onClick={() => setStep((s) => (s - 1) as 1 | 2 | 3 | 4)}>
              ← 上一步
            </PixelButton>
          )}
        </div>
        <div className="flex items-center gap-2">
          {step < 4 ? (
            <PixelButton type="button" variant="primary" onClick={() => setStep((s) => (s + 1) as 1 | 2 | 3 | 4)}>
              下一步 →
            </PixelButton>
          ) : (
            <PixelButton
              type="button"
              variant="primary"
              disabled={creating || model.expanding || model.deducingButterflies || model.regenPitching}
              onClick={() => void handleFinalSubmit()}
            >
              {creating ? "正在创建存档..." : "开启冒险"}
            </PixelButton>
          )}
        </div>
      </div>
    </div>
  );
}

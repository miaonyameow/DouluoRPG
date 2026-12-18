import { useState } from "react";
import { Wardrobe } from "./wardrobe/Wardrobe";
import type { AvatarConfig } from "../../api/client";
import { AURA_THEMES, DEFAULT_AVATAR_CONFIG } from "../left-panel/avatar";
import { Cameo } from "../left-panel/Cameo";

export * from "../left-panel/avatar";

export function PixelAvatarEditor({
  value,
  onChange,
}: {
  value: AvatarConfig;
  onChange: (next: AvatarConfig) => void;
  appearanceHint?: string;
  genderHint?: string;
}) {
  const [open,setOpen] = useState(false);
  const c = { ...DEFAULT_AVATAR_CONFIG, ...value };
  const pixel = c.pixel;
  const showPixel = pixel && pixel.enabled !== false;
  return (
    <div className="portrait-editor">
      <div className="medallion"><Cameo config={c}/></div>
      <div>
        <div role="group" aria-label="头像样式">
          <button type="button" className="wd-edit" onClick={()=>setOpen(true)}>像素捏人</button>
          {pixel && <button type="button" onClick={()=>onChange({...c,pixel:{...pixel,enabled:!showPixel}})}>
            {showPixel?"切换手绘头像":"切换像素头像"}
          </button>}
        </div>
        {open && <Wardrobe value={c} onClose={()=>setOpen(false)} onApply={onChange}/>}
        {!showPixel && <div role="group" aria-label="体型">
          {([["masculine","男性"],["feminine","女性"],["neutral","中性"]] as const).map(([type,label]) =>
            <button type="button" key={type} aria-pressed={c.body_type===type}
              onClick={()=>onChange({...c,body_type:type})}>{label}</button>)}
        </div>}
        <div role="group" aria-label="衣饰配色">
          {AURA_THEMES.map(t =>
            <button type="button" key={t.id} aria-pressed={c.outfit_primary===t.primary}
              onClick={()=>onChange({...c,outfit_primary:t.primary,outfit_secondary:t.secondary})}>
              <i style={{background:t.primary,borderColor:t.secondary}}/>{t.label}
            </button>)}
        </div>
      </div>
    </div>
  );
}

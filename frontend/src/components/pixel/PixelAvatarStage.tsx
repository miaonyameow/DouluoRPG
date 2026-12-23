import { useState } from "react";
import { Wardrobe } from "./wardrobe/Wardrobe";
import type { AvatarConfig } from "../../api/client";
import { AURA_THEMES, DEFAULT_AVATAR_CONFIG } from "../left-panel/avatar";
import { PixelCameo } from "./wardrobe/Portrait";

export * from "../left-panel/avatar";

export function PixelAvatarEditor({
  value,
  onChange,
}: {
  value: AvatarConfig;
  onChange: (next: AvatarConfig) => void;
}) {
  const [open,setOpen] = useState(false);
  const c = { ...DEFAULT_AVATAR_CONFIG, ...value };
  return (
    <div className="portrait-editor">
      <div className="medallion"><PixelCameo config={c}/></div>
      <div>
        <button type="button" className="wd-edit" onClick={()=>setOpen(true)}>像素捏人</button>
        {open && <Wardrobe value={c} onClose={()=>setOpen(false)} onApply={onChange}/>}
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

import { useEffect, useState } from "react";
import { api, type GMEditState, type AvatarConfig, type SoulBoneItem, type SoulBoneSlot } from "../../api/client";
import { useGameStore } from "../../store/gameStore";
import {
  DEFAULT_AVATAR_CONFIG,
  PixelAvatarEditor,
  SOUL_BONE_SLOT_META,
} from "../pixel/PixelAvatarStage";
import { PixelBox } from "../pixel/PixelBox";
import { PixelButton } from "../pixel/PixelButton";

interface GMEditorModalProps {
  saveId: number;
  onClose: () => void;
}

export function GMEditorModal({ saveId, onClose }: GMEditorModalProps) {
  const [draft, setDraft] = useState<GMEditState | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.getGmState(saveId).then(data => {
      if (active) setDraft(data);
    }).catch(err => {
      if (active) setError(err instanceof Error ? err.message : "读取角色失败");
    });
    return () => { active = false; };
  }, [saveId]);

  if (draft) return <GMEditor draft={draft} onClose={onClose} />;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <PixelBox variant="gold" className="p-4 space-y-3">
        <p>{error || "正在读取最新存档…"}</p>
        <PixelButton size="sm" onClick={onClose}>关闭</PixelButton>
      </PixelBox>
    </div>
  );
}

function GMEditor({ draft, onClose }: { draft: GMEditState; onClose: () => void }) {
  const { character, save: currentSave } = draft;
  const applyGmPatch = useGameStore(s => s.applyGmPatch);

  const [name, setName] = useState(character.name);
  const [title, setTitle] = useState(character.title);
  const [goldCoins, setGoldCoins] = useState(character.gold_coins);
  const [statusTagsText, setStatusTagsText] = useState(character.status_tags.join("，"));
  const [enableDouluo, setEnableDouluo] = useState(character.enable_douluo);
  const [avatarConfig, setAvatarConfig] = useState<AvatarConfig>(character.avatar_config ?? DEFAULT_AVATAR_CONFIG);
  const [soulBones, setSoulBones] = useState<SoulBoneItem[]>(character.soul_bones ?? []);
  const [newBoneSlot, setNewBoneSlot] = useState<SoulBoneSlot>("right_arm");
  const [newBoneName, setNewBoneName] = useState("");
  const [newBoneAge, setNewBoneAge] = useState(10000);
  const [newBoneSkill, setNewBoneSkill] = useState("");
  const [newBoneDesc, setNewBoneDesc] = useState("");
  const [showAvatarEditor, setShowAvatarEditor] = useState(false);
  const [douluoJson, setDouluoJson] = useState(() => JSON.stringify(character.douluo_state, null, 2));
  const [talentsJson, setTalentsJson] = useState(() => JSON.stringify(character.special_talents ?? [], null, 2));
  const [profileJson, setProfileJson] = useState(() => JSON.stringify(character.profile ?? {}, null, 2));
  const [modStatesJson, setModStatesJson] = useState(() => JSON.stringify(character.mod_states ?? {}, null, 2));
  const [inventoryJson, setInventoryJson] = useState(() => JSON.stringify(character.categorized_inventory, null, 2));
  const [location, setLocation] = useState(currentSave.current_location);
  const [weather, setWeather] = useState(currentSave.weather);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const handleSave = async () => {
    setErr(null);
    try {
      const parsedDouluo = enableDouluo ? JSON.parse(douluoJson) : undefined;
      const parsedTalents = JSON.parse(talentsJson);
      const parsedProfile = JSON.parse(profileJson);
      const parsedModStates = JSON.parse(modStatesJson);
      const parsedInv = JSON.parse(inventoryJson);
      const tags = statusTagsText === character.status_tags.join("，")
        ? character.status_tags
        : statusTagsText.split(/[,，、\n]+/)
        .map((s) => s.trim())
        .filter(Boolean);

      setSaving(true);
      await applyGmPatch(currentSave.id, {
        expected_revision: draft.revision,
        name: name.trim() || character.name,
        title: title.trim(),
        gold_coins: Math.max(0, Number(goldCoins) || 0),
        status_tags: tags,
        profile: parsedProfile,
        avatar_config: avatarConfig,
        soul_bones: soulBones,
        special_talents: parsedTalents,
        enable_douluo: enableDouluo,
        douluo_state: parsedDouluo,
        mod_states: parsedModStates,
        categorized_inventory: parsedInv,
        current_location: location.trim(),
        weather: weather.trim(),
      });
      onClose();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "JSON 格式错误，请检查");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <PixelBox variant="gold" className="w-full max-w-2xl max-h-[88vh] flex flex-col">
        <div className="flex items-center justify-between border-b-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <div>
            <h2 className="text-base font-bold text-px-gold">GM 编辑</h2>
          </div>
          <PixelButton size="sm" variant="ghost" onClick={onClose}>
            ✕
          </PixelButton>
        </div>

        <div className="overflow-y-auto p-4 space-y-3 text-xs">
          {err && (
            <div className="p-2 border-2 border-px-danger bg-px-danger/20 text-px-text">
              ⚠ {err}
            </div>
          )}

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <label className="block">
              <span className="text-px-muted">主角名</span>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="pixel-input w-full mt-1 px-2 py-1"
              />
            </label>
            <label className="block">
              <span className="text-px-muted">称号</span>
              <input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="pixel-input w-full mt-1 px-2 py-1"
              />
            </label>
            <label className="block">
              <span className="text-px-muted">金魂币</span>
              <input
                type="number"
                min={0}
                value={goldCoins}
                onChange={(e) => setGoldCoins(Number(e.target.value))}
                className="pixel-input w-full mt-1 px-2 py-1"
              />
            </label>
            <label className="block">
              <span className="text-px-muted">当前地点 / 天气</span>
              <div className="flex gap-1 mt-1">
                <input
                  value={location}
                  onChange={(e) => setLocation(e.target.value)}
                  className="pixel-input w-3/5 px-1.5 py-1"
                />
                <input
                  value={weather}
                  onChange={(e) => setWeather(e.target.value)}
                  className="pixel-input w-2/5 px-1.5 py-1"
                />
              </div>
            </label>
          </div>

          <details>
            <summary className="cursor-pointer text-px-gold">编辑状态词条</summary>
            <textarea aria-label="状态词条" value={statusTagsText}
              onChange={e=>setStatusTagsText(e.target.value)} placeholder="多个词条用逗号分隔"
              className="pixel-input w-full mt-1 px-2 py-1" rows={3}/>
          </details>

          <div className="space-y-2 border-2 border-px-border bg-px-bg/70 p-3">
            <div className="flex items-center justify-between">
              <span className="font-bold text-sm text-px-gold">
                形象与魂骨
              </span>
              <PixelButton
                type="button"
                size="sm"
                variant="secondary"
                onClick={() => setShowAvatarEditor((v) => !v)}
              >
                {showAvatarEditor ? "收起形象" : "编辑形象"}
              </PixelButton>
            </div>
            {showAvatarEditor && (
              <PixelAvatarEditor
                value={avatarConfig}
                onChange={setAvatarConfig}
                appearanceHint={character.profile?.appearance || ""}
                genderHint={character.profile?.gender || ""}
              />
            )}

            <div className="space-y-1.5 pt-1 border-t border-px-border/40">
              <div className="font-bold text-xs text-px-text">添加或替换魂骨</div>
              <div className="grid grid-cols-2 sm:grid-cols-6 gap-1.5">
                <select
                  value={newBoneSlot}
                  onChange={(e) => setNewBoneSlot(e.target.value as SoulBoneSlot)}
                  className="pixel-input px-1.5 py-1"
                >
                  {SOUL_BONE_SLOT_META.map((m) => (
                    <option key={m.slot} value={m.slot}>
                      {m.label}
                    </option>
                  ))}
                </select>
                <input
                  value={newBoneName}
                  onChange={(e) => setNewBoneName(e.target.value)}
                  placeholder="魂骨名(如八蛛矛)"
                  className="pixel-input sm:col-span-2 px-2 py-1"
                />
                <input
                  type="number"
                  min={100}
                  value={newBoneAge}
                  onChange={(e) => setNewBoneAge(Math.max(100, Number(e.target.value) || 10000))}
                  placeholder="年限"
                  className="pixel-input px-2 py-1"
                />
                <input
                  value={newBoneSkill}
                  onChange={(e) => setNewBoneSkill(e.target.value)}
                  placeholder="魂骨技名"
                  className="pixel-input sm:col-span-2 px-2 py-1"
                />
              </div>
              <div className="flex gap-1.5">
                <input
                  value={newBoneDesc}
                  onChange={(e) => setNewBoneDesc(e.target.value)}
                  placeholder="魂骨效果描述..."
                  className="pixel-input flex-1 px-2 py-1"
                />
                <PixelButton
                  type="button"
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    if (!newBoneName.trim()) return;
                    const item: SoulBoneItem = {
                      slot: newBoneSlot,
                      name: newBoneName.trim(),
                      age: newBoneAge,
                      source: "GM 编辑",
                      skill_name: newBoneSkill.trim(),
                      skill_desc: newBoneDesc.trim(),
                    };
                    setSoulBones((prev) =>
                      newBoneSlot === "external"
                        ? [...prev.filter((b) => b.name !== item.name), item]
                        : [...prev.filter((b) => b.slot !== newBoneSlot), item],
                    );
                    setNewBoneName("");
                    setNewBoneSkill("");
                    setNewBoneDesc("");
                  }}
                >
                  + 融合魂骨
                </PixelButton>
              </div>
              {soulBones.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {soulBones.map((b, idx) => (
                    <span
                      key={`${b.slot}-${b.name}-${idx}`}
                      className="px-2 py-0.5 bg-px-panel border border-px-gold text-xs flex items-center gap-1.5"
                    >
                      [{SOUL_BONE_SLOT_META.find((m) => m.slot === b.slot)?.short}] {b.name} ({b.age}年)
                      <button
                        type="button"
                        onClick={() => setSoulBones((prev) => prev.filter((_, i) => i !== idx))}
                        aria-label={"移除"+soulBones[idx].name} className="text-px-danger font-bold"
                      >
                        ✕
                      </button>
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Core Track Toggle */}
          <div className="flex flex-wrap items-center justify-between gap-4 p-2.5 bg-px-bg border border-px-border">
            <label className="inline-flex items-center gap-1.5 cursor-pointer text-px-gold font-bold">
              <input
                type="checkbox"
                checked={enableDouluo}
                onChange={(e) => setEnableDouluo(e.target.checked)}
                className="accent-px-gold"
              />
              启用标准斗罗魂师体系
            </label>
          </div>

          <details className="space-y-2">
            <summary className="cursor-pointer text-px-gold">高级编辑 · JSON</summary>
            {enableDouluo && (
              <label className="block">
                <span className="text-px-gold font-bold">
                  斗罗模块
                </span>
                <textarea
                  rows={7}
                  value={douluoJson}
                  onChange={(e) => setDouluoJson(e.target.value)}
                  className="pixel-input w-full mt-1 p-2 font-mono text-[11px]"
                />
              </label>
            )}

            <label className="block">
              <span className="text-px-gold font-bold">特殊天赋与领域</span>
              <textarea
                rows={5}
                value={talentsJson}
                onChange={(e) => setTalentsJson(e.target.value)}
                className="pixel-input w-full mt-1 p-2 font-mono text-[11px]"
              />
            </label>

            <label className="block">
              <span className="text-px-muted">角色详细档案</span>
              <textarea
                rows={5}
                value={profileJson}
                onChange={(e) => setProfileJson(e.target.value)}
                className="pixel-input w-full mt-1 p-2 font-mono text-[11px]"
              />
            </label>

            {(currentSave?.enabled_mods?.length ?? 0) > 0 && (
              <label className="block">
                <span className="text-px-gold font-bold">✦ 已启用 MOD 状态</span>
                <textarea
                  rows={7}
                  value={modStatesJson}
                  onChange={(e) => setModStatesJson(e.target.value)}
                  className="pixel-input w-full mt-1 p-2 font-mono text-[11px]"
                />
              </label>
            )}

            <label className="block">
              <span className="text-px-muted">背包</span>
              <textarea
                rows={5}
                value={inventoryJson}
                onChange={(e) => setInventoryJson(e.target.value)}
                className="pixel-input w-full mt-1 p-2 font-mono text-[11px]"
              />
            </label>
          </details>
        </div>

        <div className="flex justify-end gap-2 border-t-2 border-px-border px-4 py-3 bg-px-panel-alt">
          <PixelButton variant="secondary" onClick={onClose}>
            取消
          </PixelButton>
          <PixelButton variant="primary" disabled={saving} onClick={handleSave}>
            {saving ? "保存中..." : "应用 GM 修改"}
          </PixelButton>
        </div>
      </PixelBox>
    </div>
  );
}

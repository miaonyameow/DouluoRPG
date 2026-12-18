import { PixelAvatarEditor } from "../../pixel/PixelAvatarStage";
import { PixelBox } from "../../pixel/PixelBox";
import { PixelButton } from "../../pixel/PixelButton";
import { TALENT_CATEGORIES } from "./rules.ts";
import type { SpecialTalentCategory } from "../../../api/client.ts";
import type { InvDraftKind } from "./useCharacterDraft.ts";
import type { CreatorModel } from "./useCreator.ts";

export function ProfileStep({ model }: { model: CreatorModel }) {
  const {
    avatarConfig, setAvatarConfig, charName, setCharName, title, setTitle, age, setAge, gender,
    setGender, orientation, setOrientation, goldCoins, setGoldCoins, personality, setPersonality,
    appearance, setAppearance, background, setBackground, inventory, setInventory, itemKind,
    setItemKind, itemName, setItemName, itemSub, setItemSub, itemQty, setItemQty, itemDesc,
    setItemDesc, specialTalents, talentCatalog, customTalName, setCustomTalName, customTalCat,
    setCustomTalCat, customTalSource, setCustomTalSource, customTalDesc, setCustomTalDesc,
    computedBirthYear, handleAddItem, togglePresetTalent, handleAddCustomTalent,
  } = model;

  return (
    <div className="space-y-3">
      <PixelAvatarEditor
        value={avatarConfig}
        onChange={setAvatarConfig}
        appearanceHint={appearance}
        genderHint={gender}
      />
      <div className="grid grid-cols-2 sm:grid-cols-6 gap-2">
        <label className="block sm:col-span-2">
          <span className="text-px-muted">主角姓名 *</span>
          <input
            value={charName}
            onChange={(e) => setCharName(e.target.value)}
            placeholder="例如：林澈"
            className="pixel-input w-full mt-1 px-2 py-1.5 text-sm"
          />
        </label>
        <label className="block sm:col-span-2">
          <span className="text-px-muted">称号 / 身份（可选）</span>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="例如：剑心少年 / 史莱克新生"
            className="pixel-input w-full mt-1 px-2 py-1.5 text-sm"
          />
        </label>
        <label className="block">
          <span className="text-px-muted">
            年龄 {computedBirthYear ? `(生于${computedBirthYear}年)` : ""}
          </span>
          <input
            type="number"
            min={1}
            max={200}
            value={age}
            onChange={(e) => setAge(e.target.value)}
            className="pixel-input w-full mt-1 px-2 py-1.5 text-sm"
          />
        </label>
        <label className="block">
          <span className="text-px-muted">初始金魂币</span>
          <input
            type="number"
            min={0}
            value={goldCoins}
            onChange={(e) => setGoldCoins(Math.max(0, Number(e.target.value) || 0))}
            className="pixel-input w-full mt-1 px-2 py-1.5 text-sm"
          />
        </label>
        <label className="block sm:col-span-3">
          <span className="text-px-muted">性别（可手填）</span>
          <div className="flex gap-1 mt-1">
            <input
              value={gender}
              onChange={(e) => setGender(e.target.value)}
              className="pixel-input flex-1 px-2 py-1"
            />
            {["男", "女", "非二元"].map((g) => (
              <button
                key={g}
                type="button"
                onClick={() => {
                  setGender(g);
                  if (g === "女") setAvatarConfig((prev) => ({ ...prev, body_type: "feminine" }));
                  else if (g === "男") setAvatarConfig((prev) => ({ ...prev, body_type: "masculine" }));
                }}
                className={`px-2 border text-[11px] ${
                  gender === g ? "border-px-gold text-px-gold bg-px-panel-alt" : "border-px-border text-px-muted"
                }`}
              >
                {g}
              </button>
            ))}
          </div>
        </label>
        <label className="block sm:col-span-3">
          <span className="text-px-muted">性取向（可手填）</span>
          <div className="flex gap-1 mt-1">
            <input
              value={orientation}
              onChange={(e) => setOrientation(e.target.value)}
              className="pixel-input flex-1 px-2 py-1"
            />
            {["异性恋", "同性恋", "双性恋", "无性恋"].map((o) => (
              <button
                key={o}
                type="button"
                onClick={() => setOrientation(o)}
                className={`px-1.5 border text-[10px] ${
                  orientation === o ? "border-px-gold text-px-gold bg-px-panel-alt" : "border-px-border text-px-muted"
                }`}
              >
                {o}
              </button>
            ))}
          </div>
        </label>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
        <label className="block">
          <span className="text-px-muted">性格关键词或描述（第 4 步可 AI 扩写）</span>
          <textarea
            rows={2}
            value={personality}
            onChange={(e) => setPersonality(e.target.value)}
            placeholder="例如：冷静克制、护短、略带毒舌、重情义..."
            className="pixel-input w-full mt-1 p-2"
          />
        </label>
        <label className="block">
          <span className="text-px-muted">外貌关键词或描述（第 4 步可 AI 扩写）</span>
          <textarea
            rows={2}
            value={appearance}
            onChange={(e) => setAppearance(e.target.value)}
            placeholder="例如：黑发金瞳、身形修长、常着玄青长衫..."
            className="pixel-input w-full mt-1 p-2"
          />
        </label>
        <label className="block sm:col-span-2">
          <span className="text-px-muted">身世背景（可简写，AI 将结合开局时代与年份补完）</span>
          <textarea
            rows={2}
            value={background}
            onChange={(e) => setBackground(e.target.value)}
            placeholder="例如：落魄剑道世家遗孤，怀揣半卷残缺剑谱踏上求学之路..."
            className="pixel-input w-full mt-1 p-2"
          />
        </label>
      </div>

      {/* Initial Inventory Builder */}
      <PixelBox variant="subtle" className="p-2.5 space-y-2">
        <div className="font-bold text-px-gold">初始物品</div>
        <div className="grid grid-cols-2 sm:grid-cols-6 gap-1.5">
          <select
            value={itemKind}
            onChange={(e) => setItemKind(e.target.value as InvDraftKind)}
            className="pixel-input px-1.5 py-1"
          >
            <option value="equipment">装备 / 奇物</option>
            <option value="soul_tools">魂导器</option>
            <option value="consumables">消耗品</option>
            <option value="tokens">信物 / 剧情物</option>
          </select>
          <input
            value={itemName}
            onChange={(e) => setItemName(e.target.value)}
            placeholder="物品名称"
            className="pixel-input sm:col-span-2 px-2 py-1"
          />
          {itemKind === "consumables" ? (
            <input
              type="number"
              min={1}
              value={itemQty}
              onChange={(e) => setItemQty(Math.max(1, Number(e.target.value) || 1))}
              placeholder="数量"
              className="pixel-input px-2 py-1"
            />
          ) : (
            <input
              value={itemSub}
              onChange={(e) => setItemSub(e.target.value)}
              placeholder={itemKind === "soul_tools" ? "阶位(如二阶)" : itemKind === "tokens" ? "来源" : "品阶"}
              className="pixel-input px-2 py-1"
            />
          )}
          <input
            value={itemDesc}
            onChange={(e) => setItemDesc(e.target.value)}
            placeholder="物品效果 / 详细描述"
            className="pixel-input sm:col-span-2 px-2 py-1"
          />
        </div>
        <div className="flex justify-end">
          <PixelButton type="button" size="sm" variant="secondary" onClick={handleAddItem}>
            + 添加到初始背包
          </PixelButton>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {inventory.equipment.map((x, i) => (
            <span key={`eq-${i}`} className="px-2 py-0.5 bg-px-bg border border-px-border flex items-center gap-1.5">
              [装备] {x.name}
              <button
                type="button"
                onClick={() =>
                  setInventory((p) => ({ ...p, equipment: p.equipment.filter((_, idx) => idx !== i) }))
                }
                className="text-px-danger"
              >
                ✕
              </button>
            </span>
          ))}
          {inventory.soul_tools.map((x, i) => (
            <span key={`st-${i}`} className="px-2 py-0.5 bg-px-bg border border-px-border flex items-center gap-1.5">
              [魂导器] {x.name}
              <button
                type="button"
                onClick={() =>
                  setInventory((p) => ({ ...p, soul_tools: p.soul_tools.filter((_, idx) => idx !== i) }))
                }
                className="text-px-danger"
              >
                ✕
              </button>
            </span>
          ))}
          {inventory.consumables.map((x, i) => (
            <span key={`co-${i}`} className="px-2 py-0.5 bg-px-bg border border-px-border flex items-center gap-1.5">
              [消耗] {x.name}×{x.quantity}
              <button
                type="button"
                onClick={() =>
                  setInventory((p) => ({ ...p, consumables: p.consumables.filter((_, idx) => idx !== i) }))
                }
                className="text-px-danger"
              >
                ✕
              </button>
            </span>
          ))}
          {inventory.tokens.map((x, i) => (
            <span key={`tk-${i}`} className="px-2 py-0.5 bg-px-bg border border-px-border flex items-center gap-1.5">
              [信物] {x.name}
              <button
                type="button"
                onClick={() =>
                  setInventory((p) => ({ ...p, tokens: p.tokens.filter((_, idx) => idx !== i) }))
                }
                className="text-px-danger"
              >
                ✕
              </button>
            </span>
          ))}
        </div>
      </PixelBox>

      {/* Initial Special Talents */}
      <PixelBox variant="subtle" className="p-2.5 space-y-2">
        <div className="flex items-center justify-between">
          <span className="font-bold text-px-gold">初始特殊天赋 / 领域 / 秘法（可选，{specialTalents.length} 已选）</span>
        </div>
        <div className="flex flex-wrap gap-1.5 max-h-28 overflow-y-auto">
          {talentCatalog.map((t) => {
            const picked = specialTalents.some((x) => x.name === t.name);
            return (
              <button
                key={t.id}
                type="button"
                title={`${t.category} | ${t.desc}`}
                onClick={() => togglePresetTalent(t)}
                className={`px-2 py-1 border text-[11px] transition-colors ${
                  picked
                    ? "border-px-gold bg-px-gold/20 text-px-gold font-bold"
                    : "border-px-border bg-px-bg text-px-muted hover:text-px-text"
                }`}
              >
                {picked ? "✓ " : "+ "}
                [{t.category}] {t.name}
              </button>
            );
          })}
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-6 gap-1.5 pt-1 border-t border-px-border">
          <select
            value={customTalCat}
            onChange={(e) => setCustomTalCat(e.target.value as SpecialTalentCategory)}
            className="pixel-input px-1.5 py-1"
          >
            {TALENT_CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
          <input
            value={customTalName}
            onChange={(e) => setCustomTalName(e.target.value)}
            placeholder="自定义天赋名"
            className="pixel-input px-2 py-1"
          />
          <input
            value={customTalSource}
            onChange={(e) => setCustomTalSource(e.target.value)}
            placeholder="来源（可选）"
            className="pixel-input px-2 py-1"
          />
          <input
            value={customTalDesc}
            onChange={(e) => setCustomTalDesc(e.target.value)}
            placeholder="效果描述"
            className="pixel-input sm:col-span-2 px-2 py-1"
          />
          <PixelButton type="button" size="sm" variant="secondary" onClick={handleAddCustomTalent}>
            + 添加
          </PixelButton>
        </div>
      </PixelBox>
    </div>
  );
}

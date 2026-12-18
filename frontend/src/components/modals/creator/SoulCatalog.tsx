import { QUALITY_OPTIONS } from "./rules.ts";
import type { CreatorModel } from "./useCreator.ts";

export function SoulCatalog({ model }: { model: CreatorModel }) {
  const {
    msCatalog, msSearch, setMsSearch, msQualityFilter, setMsQualityFilter, msEraOnly,
    setMsEraOnly, filteredMsCatalog, applyCatalogSoul,
  } = model;

  return (
    <div className="p-2.5 bg-px-panel-alt/50 border border-px-gold/40 space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-bold text-px-gold">
          原著武魂数据库选择（共 {filteredMsCatalog.length} / {msCatalog.length} 种）
        </span>
        <div className="flex flex-wrap items-center gap-1.5">
          <input
            value={msSearch}
            onChange={(e) => setMsSearch(e.target.value)}
            placeholder="搜索武魂名/属性/原著人物..."
            className="pixel-input px-2 py-1 w-44"
          />
          <select
            value={msQualityFilter}
            onChange={(e) => setMsQualityFilter(e.target.value)}
            className="pixel-input px-1.5 py-1"
          >
            <option value="all">全部品质</option>
            {QUALITY_OPTIONS.map((o) => (
              <option key={o.grade} value={o.grade}>
                {o.label}
              </option>
            ))}
          </select>
          <label className="inline-flex items-center gap-1 text-[11px] text-px-muted cursor-pointer">
            <input
              type="checkbox"
              checked={msEraOnly}
              onChange={(e) => setMsEraOnly(e.target.checked)}
              className="accent-px-gold"
            />
            仅本时代
          </label>
        </div>
      </div>

      <div className="max-h-48 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 gap-1.5 pr-1">
        {filteredMsCatalog.map((item) => (
          <div
            key={item.id}
            className="bg-px-bg border border-px-border p-2 flex flex-col justify-between gap-1.5"
          >
            <div>
              <div className="flex items-center justify-between gap-1">
                <span className="font-bold text-px-text">{item.name}</span>
                <span className="px-1 py-0.2 text-[10px] bg-px-panel-alt border border-px-gold/60 text-px-gold font-bold shrink-0">
                  {item.quality_grade}·{item.quality_label}
                </span>
              </div>
              <div className="text-[10px] text-px-muted mt-0.5">
                {item.type} · {item.attributes.join("/")}
              </div>
              <div className="text-[11px] text-px-text/80 mt-0.5 line-clamp-2">
                {item.traits}
              </div>
            </div>
            <div className="flex items-center justify-between gap-1 pt-1 border-t border-px-border/60">
              <span className="text-[10px] text-px-muted truncate">
                代表：{item.notable_users.slice(0, 2).join("、")}
              </span>
              <div className="flex gap-1 shrink-0">
                <button
                  type="button"
                  onClick={() => applyCatalogSoul(item, "replace")}
                  className="px-1.5 py-0.5 bg-px-gold/10 text-px-gold font-bold text-[10px]"
                >
                  套用
                </button>
                <button
                  type="button"
                  onClick={() => applyCatalogSoul(item, "append")}
                  className="px-1.5 py-0.5 border border-px-highlight text-px-text hover:text-px-gold text-[10px]"
                >
                  +双生
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

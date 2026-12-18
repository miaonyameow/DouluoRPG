import { useLayoutEffect, useRef, useState } from "react";
import { api, type EventInfo, type MemoryItem, type MemorySource, type SaveItem } from "../../api/client";
import { useGameFields } from "../../store/gameStore";
import { Ink } from "../Ink";
import "./chronicle.css";

function SourceNotes({ memory }: { memory: MemoryItem }) {
  const [notes, setNotes] = useState<MemorySource[]>();
  const [failed, setFailed] = useState(false);
  return (
    <details
      onToggle={(e) => {
        if (!e.currentTarget.open || notes) return;
        setFailed(false);
        void api
          .getMemorySources(memory.save_id, memory.id)
          .then(setNotes)
          .catch(() => setFailed(true));
      }}
    >
      <summary className="text-px-gold cursor-pointer">逐回合纪要</summary>
      {failed
        ? "读取失败，请重新展开"
        : !notes
          ? "读取中…"
          : notes.map((note, index) => (
              <p key={index} className="mt-2 leading-relaxed break-words text-px-text">
                <span className="text-px-muted">
                  #{note.start_turn} {note.event_date} {note.location}{" "}
                </span>
                {note.summary_text}
              </p>
            ))}
    </details>
  );
}

const filters = ["全部", "重要", "未了", "世界事实"] as const;
const blank: EventInfo = {
  title: "",
  people: [],
  known_by: [],
  important: false,
  pending: false,
  consequence: "",
  always: true,
};
const names = (value: string) => [
  ...new Set(
    value
      .split(/[,，、]/)
      .map((x) => x.trim())
      .filter(Boolean),
  ),
];

function Editor({
  save,
  original,
  fact,
  onClose,
}: {
  save: SaveItem;
  original?: MemoryItem;
  fact: boolean;
  onClose: () => void;
}) {
  const { addMemory, editMemory, removeMemory } = useGameFields("addMemory", "editMemory", "removeMemory");
  const [isFact, setFact] = useState(fact);
  const [info, set] = useState(original?.event ?? blank);
  const [people, setPeople] = useState(info.people.join("、"));
  const [viewers, setViewers] = useState(info.known_by.join("、"));
  const [text, setText] = useState(original?.summary_text ?? "");
  const [date, setDate] = useState(original?.event_date ?? save.current_date);
  const [location, setLoc] = useState(original?.location ?? save.current_location);
  const [busy, pending] = useState(false);
  const [error, fail] = useState("");
  const [confirm, ask] = useState(false);
  const changed =
    original &&
    (original.summary_text !== text.trim() ||
      original.event_date !== date.trim() ||
      original.location !== location.trim());
  async function apply(deleting = false) {
    if (busy) return;
    pending(true);
    fail("");
    const event = {
      ...info,
      title: info.title.trim(),
      people: names(people),
      known_by: names(viewers),
      pending: !isFact && info.pending,
      consequence: info.consequence.trim(),
    };
    const data = { event, event_date: date, location, summary_text: text.trim() };
    try {
      if (deleting && original) await removeMemory(original.id);
      else if (original)
        await editMemory(original.id, {
          ...data,
          memory_type: isFact ? "HEM" : original.memory_type === "STM" && !event.pending ? "STM" : "LTM",
        });
      else await addMemory({ ...data, memory_type: isFact ? "HEM" : "LTM" });
      onClose();
    } catch (e) {
      fail(e instanceof Error ? e.message : "保存失败，请重试");
    } finally {
      pending(false);
    }
  }
  return (
    <form
      className="chron-edit"
      onSubmit={(e) => {
        e.preventDefault();
        void apply();
      }}
    >
      <fieldset disabled={busy}>
        <div className="chron-row">
          <h3>
            {original ? "编辑" : "新增"}
            {isFact ? "世界事实" : "手记"}
          </h3>
          <button type="button" onClick={onClose}>
            取消
          </button>
        </div>
        <input
          placeholder="标题（选填）"
          aria-label="标题"
          maxLength={80}
          value={info.title}
          onChange={(e) => set({ ...info, title: e.target.value })}
        />
        <textarea
          aria-label="内容"
          required
          placeholder={isFact ? "记录世界设定或已确定的事实" : "写下这段往事…"}
          rows={5}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <div className="chron-row">
          <label>
            <input
              type="checkbox"
              checked={info.important}
              onChange={(e) => set({ ...info, important: e.target.checked })}
            />
            重要
          </label>
          {!isFact && (
            <label>
              <input
                type="checkbox"
                checked={info.pending}
                onChange={(e) => set({ ...info, pending: e.target.checked })}
              />
              未了
            </label>
          )}
          <label>
            <input type="checkbox" checked={isFact} onChange={(e) => setFact(e.target.checked)} />
            世界事实
          </label>
        </div>
        {isFact && (
          <label>
            叙事引用
            <select
              value={info.always ? "fixed" : "recall"}
              onChange={(e) => set({ ...info, always: e.target.value === "fixed" })}
            >
              <option value="fixed">每回合常驻</option>
              <option value="recall">相关时召回</option>
            </select>
          </label>
        )}
        <input
          aria-label="后续影响"
          placeholder="后续影响或待办"
          value={info.consequence}
          maxLength={300}
          onChange={(e) => set({ ...info, consequence: e.target.value })}
        />
        <input
          aria-label="关联人物"
          placeholder="关联人物，用顿号分隔"
          value={people}
          onChange={(e) => setPeople(e.target.value)}
        />
        <input
          aria-label="知情范围"
          placeholder="知情者，用顿号分隔"
          value={viewers}
          onChange={(e) => setViewers(e.target.value)}
        />
        <input aria-label="日期" placeholder="日期" value={date} onChange={(e) => setDate(e.target.value)} />
        <input
          aria-label="地点"
          placeholder="地点"
          value={location}
          onChange={(e) => setLoc(e.target.value)}
        />
        {original?.has_sources && changed && (
          <small>修改内容、日期或地点会移除原纪要，避免旧信息再次被引用。</small>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="chron-row">
          {original && (
            <button
              type="button"
              className="chron-remove"
              onClick={() => (confirm ? void apply(true) : ask(true))}
            >
              {confirm ? "确认删除" : "删除"}
            </button>
          )}
          <button type="submit" className="chron-save" disabled={!text.trim()}>
            保存
          </button>
        </div>
      </fieldset>
    </form>
  );
}

export function Chronicle({ save }: { save: SaveItem }) {
  const { memories, editMemory, compactStmMemories } = useGameFields(
    "memories",
    "editMemory",
    "compactStmMemories",
  );
  const [filter, choose] = useState<(typeof filters)[number]>("全部");
  const [query, search] = useState("");
  const [draft, edit] = useState<MemoryItem | "new" | null>(null);
  const [limit, more] = useState(40);
  const [busy, pending] = useState(false);
  const [error, fail] = useState("");
  const root = useRef<HTMLDivElement>(null);
  const scroll = useRef(0);
  useLayoutEffect(() => {
    const parent = root.current?.parentElement;
    if (!parent) return;
    parent.scrollTop = draft ? 0 : scroll.current;
    if (!draft) scroll.current = 0;
  }, [draft, filter, query]);
  function start(item: MemoryItem | "new") {
    scroll.current = root.current?.parentElement?.scrollTop ?? 0;
    edit(item);
  }
  async function change(fn: () => Promise<unknown>) {
    pending(true);
    fail("");
    try {
      await fn();
    } catch (e) {
      fail(e instanceof Error ? e.message : "操作失败，请重试");
    } finally {
      pending(false);
    }
  }
  const q = query.toLowerCase().trim();
  const turn = /^#\d+$/.test(q) ? Number(q.slice(1)) : null;
  const list = memories
    .filter((m) => {
      const e = m.event ?? blank;
      if (filter === "重要" && !e.important) return false;
      if (filter === "未了" && (!e.pending || m.memory_type === "HEM")) return false;
      if (filter === "世界事实" && m.memory_type !== "HEM") return false;
      if (turn !== null) return m.start_turn <= turn && turn <= m.end_turn;
      return [e.title, m.summary_text, m.location, m.event_date, e.consequence, ...e.people, ...e.known_by]
        .join(" ")
        .toLowerCase()
        .includes(q);
    })
    .sort((a, b) => b.end_turn - a.end_turn || b.id - a.id);
  return (
    <div className="chronicle" ref={root}>
      {draft ? (
        <Editor
          save={save}
          original={draft === "new" ? undefined : draft}
          fact={draft === "new" ? filter === "世界事实" : draft.memory_type === "HEM"}
          onClose={() => edit(null)}
        />
      ) : (
        <>
          <header>
            <div className="chron-row">
              <label className="chron-search">
                <Ink name="search" />
                <input
                  type="search"
                  aria-label="搜索往事"
                  placeholder="人物、地点、#回合…"
                  value={query}
                  onChange={(e) => {
                    more(40);
                    search(e.target.value);
                  }}
                />
              </label>
              <button onClick={() => start("new")}>
                <Ink name="plus" />
                {filter === "世界事实" ? "事实" : "手记"}
              </button>
            </div>
            <nav aria-label="往事筛选">
              {filters.map((f) => (
                <button
                  key={f}
                  aria-pressed={filter === f}
                  onClick={() => {
                    more(40);
                    choose(f);
                  }}
                >
                  {f}
                </button>
              ))}
            </nav>
            {error && <p role="alert">{error}</p>}
          </header>
          {!list.length && (
            <p className="chron-empty">
              {q
                ? "没有匹配的往事"
                : filter === "未了"
                  ? "暂无未了事项"
                  : filter === "重要"
                    ? "尚未标记重要事件"
                    : filter === "世界事实"
                      ? "暂无世界事实"
                      : "尚无往事"}
            </p>
          )}
          {list.slice(0, limit).map((m, index) => {
            const e = m.event ?? blank;
            const fact = m.memory_type === "HEM";
            return (
              <section key={m.id}>
                {(index === 0 || m.event_date !== list[index - 1].event_date) && (
                  <h3>{m.event_date || "日期未记"}</h3>
                )}
                <article data-important={e.important} data-fact={fact}>
                  <div className="chron-meta">
                    <span>
                      {m.start_turn === 0 ? "开篇" : "#" + m.start_turn}
                      {m.end_turn !== m.start_turn && "–" + m.end_turn}
                      {m.location && " · " + m.location}
                    </span>
                    <button
                      disabled={busy}
                      title={e.important ? "取消重要" : "标为重要"}
                      aria-pressed={e.important}
                      onClick={() => change(() => editMemory(m.id, { event: { important: !e.important } }))}
                    >
                      <Ink name="bookmark" />
                    </button>
                    <button title="编辑往事" disabled={busy} onClick={() => start(m)}>
                      <Ink name="edit" />
                    </button>
                  </div>
                  {fact && <small>世界事实 · {e.always ? "常驻" : "按需"}</small>}
                  {e.title && <h4>{e.title}</h4>}
                  <p>{m.summary_text}</p>
                  {e.consequence && <p className="chron-hook">{e.consequence}</p>}
                  {!!e.people.length && <small>相关 · {e.people.join("、")}</small>}
                  {!!e.known_by.length && <small>知情者 · {e.known_by.join("、")}</small>}
                  {e.resolved && !fact && <small>已了</small>}
                  {e.pending && !fact && (
                    <div className="chron-row chron-pending">
                      未了
                      <button
                        disabled={busy}
                        onClick={() => change(() => editMemory(m.id, { event: { pending: false } }))}
                      >
                        标为已了
                      </button>
                    </div>
                  )}
                  {m.has_sources && <SourceNotes memory={m} />}
                </article>
              </section>
            );
          })}
          {limit < list.length && (
            <button className="chron-earlier" onClick={() => more(limit + 40)}>
              更早的往事 ↓
            </button>
          )}
          {filter === "全部" && !q && memories.some((m) => m.memory_type === "STM") && (
            <details className="chron-manage">
              <summary>整理手记</summary>
              <button disabled={busy} onClick={() => change(() => compactStmMemories(true))}>
                提前归档本段纪要
              </button>
            </details>
          )}
        </>
      )}
    </div>
  );
}

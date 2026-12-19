import {Slot} from "../../mods/Slot";
import { useRef, useState } from "react";
import { useGameFields } from "../../store/gameStore";
import { requestJson } from "../../api/http";
import "./living.css";

export type Update = (body: Record<string, unknown>) => Promise<void>;
type Letter = {
  id: number;
  kind: string;
  text: string;
  name: string;
  date: string;
  status?: string;
  due?: boolean;
};
type Book = {
  summary?: {
    days: number;
    date: string;
    counts: Record<string, number>;
    gain: number;
    fatigue: number;
    mp: number;
    reason: string;
  };
  pulse: number;
  relics: { name: string; origin: string; date: string; event: string }[];
  cases: {
    name: string;
    id: number;
    action: string;
    town: string;
    date: string;
    truth?: string;
    proof: string[];
  }[];
  campus: string[];
  school?: {
    town: string;
    term: number;
    peers: string[];
    study: number;
    monitor: boolean;
    exam: string;
    failures: number;
    graduate?: boolean;
  };
  saved: Letter[];
  tokens: string[];
  incidents: { id: number; title: string; text: string; date: string; end: string; actions: string[] }[];
  past: {
    id: number;
    title: string;
    text: string;
    date: string;
    result: string;
    choice: string;
    parent?: number;
  }[];
  ripples: { turn: number; text: string; action: string | null }[];
  moments: { date: string; text: string; turn: number; choice: string }[];
  scene: string;
  battle: {
    range?: string;
    units?: Record<string, { guard: number; mp: number; last: string }>;
    targets?: Record<string, number>;
    guard?: number;
    enemy?: number;
    rescue?: number;
  };
  groups: {
    town: string;
    name: string;
    task: string;
    stat: string;
    rank: string;
    rep: number;
    progress: number;
    funds: number;
    disrupted: boolean;
    action: string;
  }[];
  civic: { date: string; text: string }[];
  paper: {
    title: string;
    date: string;
    sent: string;
    source: string;
    origin: string;
    rating: string;
    route: string;
    text: string;
    disputed: boolean;
  }[];
  people: {
    reunion: string;
    losses: number;
    stance: string;
    history: string[];
    seen?: { level: number | null; rings: number; condition: string } | null;
    story: string[];
    name: string;
    relation: string;
    mood: string[];
    links: Record<string, string>;
    alive: boolean;
    events: { turn: number; quote: string; date: string; gap: number }[];
  }[];
  settings: Record<string, boolean>;
  presets: Record<string, Record<string, boolean>>;
  date: string;
  revision: number;
  resume: string;
  log: Letter[];
  outbox: Letter[];
  promises: Letter[];
};
const days = ["一", "二", "三", "四", "五", "六", "七"];
const labels: Record<string, string> = { 修: "冥想", 体: "淬体", 技: "演练", 课: "研读", 休: "休整" };
import { restored, templateKey, planCommand } from "./planner";

export function Living({ blocked }: { blocked: boolean }) {
  const { currentSaveId, draftInput, setDraftInput, selectSave } = useGameFields(
    "currentSaveId",
    "draftInput",
    "setDraftInput",
    "selectSave",
  );
  const modal = useRef<HTMLDialogElement>(null);
  const [book, set] = useState<Book>();
  const [busy, wait] = useState(false);
  const [error, report] = useState("");
  const [tab, go] = useState("计划");
  const [week, plan] = useState(restored);
  const [length, duration] = useState(30);
  const url = "/api/saves/" + currentSaveId + "/living";
  async function refresh(body?: Record<string, unknown>) {
    wait(true);
    report("");
    try {
      set(
        await requestJson<Book>(
          url + (body ? "?expected=" + book?.revision : ""),
          body ? { method: "POST", body: JSON.stringify(body) } : undefined,
        ),
      );
      if (body?.op === "send") {
        write("");
        coins(0);
        delay(0);
        attach("");
        if (currentSaveId && (gold || token)) await selectSave(currentSaveId);
      }
    } catch (e) {
      report(String(e));
    } finally {
      wait(false);
    }
  }
  function useAction(text: string) {
    if (draftInput.trim() && !confirm("替换当前未发送的行动？")) return;
    setDraftInput(text);
    modal.current?.close();
  }
  const [selected, choose] = useState("");
  const [letter, write] = useState("");
  const [gold, coins] = useState(0);
  const [waitDays, delay] = useState(0);
  const [token, attach] = useState("");
  const [due, when] = useState(7);
  const tabs = ["世事", "计划", "故人", "书信", "风闻", "城事", "战局", "年表", "规则"];
  return (
    <>
      <button
        className="growth-trigger"
        disabled={blocked}
        onClick={() => {
          set(undefined);
          modal.current?.showModal();
          void refresh();
        }}
      >
        人间志 ↗
      </button>
      <dialog className="training living" ref={modal}>
        <header>
          <strong>人间志　{book?.date}</strong>
          <button onClick={() => modal.current?.close()}>合上</button>
        </header>
        <nav>
          {tabs.map((t) => (
            <button key={t} aria-pressed={tab === t} onClick={() => go(t)}>
              {t}
            </button>
          ))}
        </nav>
        {error && (
          <p role="alert">
            {error} <button onClick={() => void refresh()}>刷新</button>
          </p>
        )}
        {book && (
          <fieldset disabled={busy || blocked}>
            {tab === "世事" && (
              <>
                <h4>可介入 · {book.incidents.length} 件</h4>
                <p>
                  选择后填入行动栏，发送才会结算。亲自处理消耗 15 疲劳，远程可筹款。继续计划可能错过期限。
                </p>
                {book.incidents.map((e) => (
                  <article key={e.id}>
                    <b>
                      #{e.id} {e.title}
                    </b>
                    <p>{e.text}</p>
                    <small>
                      {e.date} 至 {e.end}
                    </small>
                    <div className="folio">
                      {e.actions.map((a) => (
                        <button key={a} onClick={() => useAction(a)}>
                          {a.split("｜").at(-1)}
                        </button>
                      ))}
                    </div>
                  </article>
                ))}
                <h4>往事</h4>
                {book.past.map((e) => (
                  <article key={e.id}>
                    <b>
                      #{e.id} {e.title} · {e.result} {e.parent && " ← #" + e.parent}
                    </b>
                    <p>
                      {e.date} · {e.choice}
                    </p>
                    {e.text}
                  </article>
                ))}
              </>
            )}
            {tab === "年表" && (
              <>
                <details>
                  <summary>信物流转 · {book.relics.length} 笔</summary>
                  {book.relics.map((x, i) => (
                    <article key={i}>
                      {x.name} · {x.origin}
                      <p>
                        {x.date} · {x.event}
                      </p>
                    </article>
                  ))}
                </details>
                <h4>人生转折 · 最近 {book.moments.length} 则</h4>
                {book.moments.map((m) => (
                  <article key={m.turn}>
                    <small>
                      {m.date} · 第 {m.turn} 回
                    </small>
                    <p>{m.choice}</p>
                    <b>↳ {m.text}</b>
                  </article>
                ))}
                <h4>已知的世界变化</h4>
                {book.ripples.map((r, i) => (
                  <article key={i}>
                    <small>
                      第 {r.turn} 回 · {r.action || "世界事件"}
                    </small>
                    <p>{r.text}</p>
                  </article>
                ))}
                <h4>故人番外 · 据共同经历编写</h4>
                {book.people
                  .filter((p) => p.story.length)
                  .map((p) => (
                    <details className="plans" key={p.name}>
                      <summary>{p.story[0]}</summary>
                      {p.story.slice(1).map((s, i) => (
                        <p key={i}>{s}</p>
                      ))}
                    </details>
                  ))}
              </>
            )}
            {tab === "战局" && (
              <>
                <h4>
                  {book.battle.guard
                    ? "交战中 · 我方 " +
                      book.battle.guard +
                      " / 对方 " +
                      book.battle.enemy +
                      " · 掩护 " +
                      book.battle.rescue +
                      "/3"
                    : "自由行动与战斗"}
                </h4>
                <p>
                  情境 · {book.scene}　{book.battle.range} <br />
                  {Object.entries(book.battle.units ?? {}).map(([n, v]) => (
                    <span key={n}>
                      {n} · 架势 {v.guard} · 魂力 {v.mp} · {v.last}
                      <br />
                    </span>
                  ))}
                  {Object.entries(book.battle.targets ?? {}).map(([n, v]) => (
                    <span key={n}>
                      敌方 {n} · {v}
                      <br />
                    </span>
                  ))}
                  开战时点名敌人与队友。拉开距离方便牵制和撤退，雨雾妨碍远攻，近身或结阵改变加值。发起战斗后自由输入战术，写出已掌握的技能名称可施技。点名同地友好伙伴可获得协同加值。成功掩护三次即可救出同伴，也可撤退。
                </p>
                <div className="folio">
                  {(book.battle.guard
                    ? ["正面进攻", "佯攻牵制", "掩护同伴撤离", "尝试撤退"]
                    : ["主动迎战敌人", "【请求判定】", "【战术分析】"]
                  ).map((t) => (
                    <button key={t} onClick={() => useAction(t)}>
                      {t}
                    </button>
                  ))}
                </div>
              </>
            )}
            {tab === "城事" && (
              <>
                <h4>学务与议事</h4>
                {book.school ? (
                  <article>
                    <b>
                      {book.school.town} ·{" "}
                      {book.school.graduate ? "毕业生" : "第 " + book.school.term + " 学期"}{" "}
                      {book.school.monitor && " · 班长"}
                    </b>
                    <p>
                      学分 {book.school.study} / 6 · 期末 {book.school.exam} · 留级 {book.school.failures}
                    </p>
                    同窗 · {book.school.peers.join("、") || "尚未结识"}
                  </article>
                ) : (
                  <p>
                    入学后每学期 30 天，三期毕业。计划研读得 1 学分，淬体两天得 1 学分，满 6
                    分到「世事」应考。
                  </p>
                )}
                <div className="folio">
                  {book.campus.map((a) => (
                    <button key={a} onClick={() => useAction(a)}>
                      {a.split("｜")[1]}
                    </button>
                  ))}
                </div>
                <p>组织声望满 8 可动用 8 经费换取 32 项目进度，其他已接触的当地组织声望各降 2。</p>
                <h4>地方差事 · 每次两天</h4>
                <p>地方声望达到 8 和 24 时晋升。经费按周恢复，项目会随时间和贡献推进。</p>
                {book.groups.map((g) => (
                  <article key={g.name}>
                    <b>
                      {g.town} · {g.name}
                    </b>
                    　{g.rank} · 声望 {g.rep}
                    <p>
                      {g.task}　{g.progress}% · 经费 {g.funds} 金魂币 {g.disrupted && " · 受灾，报酬减半"}
                    </p>
                    <button onClick={() => useAction(g.action)}>接下差事 · {g.stat} DC 12</button>
                  </article>
                ))}
                {book.civic.map((c, i) => (
                  <p key={i}>
                    {c.date} · {c.text}
                  </p>
                ))}
              </>
            )}
            {tab === "风闻" && (
              <>
                <h4>实地访查</h4>
                {book.cases.map((c) => (
                  <article key={c.id}>
                    <b>
                      #{c.id} {c.town} · {c.name}
                    </b>{" "}
                    {c.date}
                    {c.proof.map((p) => (
                      <p key={p}>{p}</p>
                    ))}
                    {c.truth ? (
                      <strong>查明 · {c.truth}</strong>
                    ) : (
                      <button onClick={() => useAction(c.action)}>{c.action.split("｜")[2]} · 一天</button>
                    )}
                  </article>
                ))}
                <h4>斗罗风闻报 · 已送达 {book.paper.length} 则</h4>
                <p>同地即达，同城次日，异地三日。传闻可能不完整，异说仅表示报道内容不同。</p>
                {book.paper.map((r, i) => (
                  <article key={i}>
                    <b>{r.title}</b>　{r.disputed ? "有不同说法" : r.rating}
                    <p>{r.text}</p>
                    <small>
                      {r.origin} · {r.source}　{r.route}
                      <br />
                      {r.sent} 发 · {r.date} 收
                    </small>
                    <br />
                    <button
                      onClick={() =>
                        useAction("我去查证" + r.source + "关于「" + r.title + "」的说法，先找独立证人。")
                      }
                    >
                      查证此事
                    </button>
                  </article>
                ))}
              </>
            )}
            {tab === "书信" && (
              <>
                <h4>寄信与约定</h4>
                <label>
                  收件人
                  <select value={selected} onChange={(e) => choose(e.target.value)}>
                    <option value="">请选择已结识的人物</option>
                    {book.people
                      .filter((p) => p.alive)
                      .map((p) => (
                        <option key={p.name}>{p.name}</option>
                      ))}
                  </select>
                </label>
                <label>
                  正文或约定内容
                  <textarea
                    rows={3}
                    maxLength={240}
                    value={letter}
                    onChange={(e) => write(e.target.value)}
                  />
                </label>
                <div className="folio">
                  <button
                    disabled={!selected || !letter.trim()}
                    onClick={() =>
                      void refresh({
                        op: "send",
                        name: selected,
                        text: letter,
                        gold,
                        wait: waitDays,
                        token,
                      })
                    }
                  >
                    寄出
                  </button>
                  <input
                    aria-label="约定天数"
                    style={{ width: 72 }}
                    type="number"
                    min={1}
                    max={365}
                    value={due}
                    onChange={(e) => when(+e.target.value)}
                  />
                  天后
                  <button
                    disabled={!selected || !letter.trim()}
                    onClick={() => void refresh({ op: "promise", name: selected, text: letter, days: due })}
                  >
                    记下约定
                  </button>
                </div>
                <details>
                  <summary>寄送设置 · 附件寄出时扣除，退信归还</summary>
                  <label>
                    延后天数
                    <input
                      type="number"
                      min={0}
                      max={365}
                      value={waitDays}
                      onChange={(e) => delay(+e.target.value)}
                    />
                  </label>
                  <label>
                    随信金币
                    <input type="number" min={0} value={gold} onChange={(e) => coins(+e.target.value)} />
                  </label>
                  <label>
                    附信物
                    <select value={token} onChange={(e) => attach(e.target.value)}>
                      <option value="">无</option>
                      {book.tokens.map((t, i) => (
                        <option key={i}>{t}</option>
                      ))}
                    </select>
                  </label>
                </details>
                <p>行动中写下「我答应小青7天后一起切磋」或「我承诺小青取得第三魂环时见面」可自动立约。</p>
                {book.promises.map((e) => (
                  <article key={e.id}>
                    {e.date} · {e.name} · {e.status}
                    <p>{e.text}</p>
                    {e.status === "待履行" && (
                      <button
                        disabled={!e.due}
                        title={e.due ? undefined : "约定日期还没到"}
                        onClick={() => void refresh({ op: "honor", name: e.name, id: e.id })}
                      >
                        确认已履行
                      </button>
                    )}
                  </article>
                ))}
                <h4>珍藏</h4>
                {book.saved.map((s) => (
                  <article key={s.id}>
                    {s.name} · {s.date}
                    <p>{s.text}</p>
                    <button onClick={() => void refresh({ op: "keep", id: s.id })}>取消珍藏</button>
                  </article>
                ))}
                <h4>往来笺</h4>
                {book.outbox.map((e) => (
                  <p key={e.id}>
                    在途 · {e.name} · 预计 {e.date} 送达
                  </p>
                ))}
                {book.log
                  .filter((e) => e.kind !== "约定")
                  .map((e) => (
                    <article key={e.id}>
                      <b>
                        {e.kind} · {e.name}
                      </b>
                      　{e.date}
                      <p>{e.text}</p>
                      <button onClick={() => void refresh({ op: "keep", id: e.id })}>
                        {book.saved.some((s) => s.id === e.id) ? "移出珍藏" : "珍藏"}
                      </button>
                      {e.kind.includes("信") && (
                        <button
                          onClick={() => {
                            choose(e.name);
                            write("");
                            modal.current?.scrollTo(0, 0);
                          }}
                        >
                          写给{e.name}
                        </button>
                      )}
                    </article>
                  ))}
              </>
            )}
            {tab === "故人" && (
              <>
                <h4>相识 {book.people.length} 人 · 点击姓名追溯交集</h4>
                <div className="folio">
                  {book.people.map((p) => (
                    <button key={p.name} aria-pressed={selected === p.name} onClick={() => choose(p.name)}>
                      {p.name}
                    </button>
                  ))}
                </div>
                {book.people
                  .filter((p) => p.name === selected)
                  .map((p) => (
                    <article key={p.name}>
                      <b>
                        {p.name} · {p.relation}
                      </b>
                      　{p.mood.join("，")}
                      {p.losses > 0 && <p>交锋旧账 · 败于你手 {p.losses} 次</p>}
                      {p.reunion && <p>{p.reunion}</p>}
                      {p.stance && (
                        <>
                          <p>我对{p.name}</p>
                          <div className="folio">
                            {["信赖", "观望", "疏远"].map((value) => (
                              <button
                                key={value}
                                aria-pressed={p.stance === value}
                                onClick={() => void refresh({ op: "stance", value, name: p.name })}
                              >
                                {value}
                              </button>
                            ))}
                          </div>
                          {p.history.map((h) => (
                            <p key={h}>{h}</p>
                          ))}
                        </>
                      )}
                      {p.seen && (
                        <p>
                          上次相见 · {p.seen.level ? p.seen.level + "级 · " + p.seen.rings + "环 · " : ""}
                          {p.seen.condition}
                        </p>
                      )}
                      <div>
                        {Object.entries(p.links).map(([name, rel]) => (
                          <button key={name} onClick={() => choose(name)}>
                            → {name} · {rel}
                          </button>
                        ))}
                      </div>
                      {p.events.map((e, i) => (
                        <p key={i}>
                          {e.date} · 第 {e.turn} 回 {e.gap >= 90 && " · 阔别 " + e.gap + " 天重逢"}
                          <br />
                          {e.quote}
                        </p>
                      ))}
                      {!p.events.length && <p>尚无共同经历。</p>}
                    </article>
                  ))}
              </>
            )}
            {tab === "规则" && (
              <>
                <h4>此存档的世界规则</h4>
                <p>
                  主角传奇保留世事、考试和约定窗口。真实大陆按期推进。命运无常的地方危机间隔缩短至 60
                  天，期限缩短至 3 天。
                </p>
                <label>
                  世界脉冲间隔
                  <select
                    value={book.pulse}
                    onChange={(e) => void refresh({ op: "pulse", interval: +e.target.value })}
                  >
                    {[4, 8, 16].map((n) => (
                      <option key={n} value={n}>
                        {n} 回合或单次推进 {(n * 7) / 4} 天
                      </option>
                    ))}
                  </select>
                </label>
                <div className="folio">
                  {Object.entries(book.presets).map(([key, settings]) => (
                    <button
                      key={key}
                      aria-pressed={Object.keys(settings).every((k) => settings[k] === book.settings[k])}
                      onClick={() => void refresh({ op: "settings", settings })}
                    >
                      {key}
                    </button>
                  ))}
                </div>
                <p>
                  默认「真实大陆」。收藏可优先收到来信，不加快成长。关闭死亡时自动剧情将死亡改为受伤。关闭偏离限制自动推演，手动干预仍有效。关闭重要消息暂停后，计划可能跨过约定日期并导致失约。退出游戏后时间暂停。
                </p>
                {Object.entries(book.settings).map(([k, v]) => (
                  <label className="rule" key={k}>
                    <input
                      type="checkbox"
                      checked={v}
                      onChange={() =>
                        void refresh({ op: "settings", settings: { ...book.settings, [k]: !v } })
                      }
                    />
                    {k}
                  </label>
                ))}
              </>
            )}
            {book.incidents.length > 0 && tab !== "世事" && (
              <button onClick={() => go("世事")}>世事 · {book.incidents.length} 件待处理</button>
            )}
            {tab === "计划" && (
              <>
                {book.resume && (
                  <div className="folio">
                    <b>中断的计划</b>
                    <button onClick={() => useAction(book.resume)}>
                      继续 {book.resume.split("｜")[1]} 天
                    </button>
                    <button onClick={() => void refresh({ op: "cancel" })}>放弃余程</button>
                  </div>
                )}
                {book.summary && (
                  <article>
                    <b>
                      {book.summary.date} · {book.summary.reason}
                    </b>
                    <p>
                      {Object.entries(book.summary.counts)
                        .map(([k, n]) => labels[k] + " " + n + "天")
                        .join(" · ")}
                    </p>
                    进度 +{book.summary.gain}% · 疲劳变化 {book.summary.fatigue} · 魂力变化{" "}
                    {book.summary.mp}
                  </article>
                )}
                <h4>七日一轮</h4>
                <div className="week">
                  {days.map((d, i) => (
                    <label key={d}>
                      第{d}日
                      <select
                        value={week[i]}
                        onChange={(e) => plan(week.slice(0, i) + e.target.value + week.slice(i + 1))}
                      >
                        {Object.entries(labels).map(([k, v]) => (
                          <option key={k} value={k}>
                            {v}
                          </option>
                        ))}
                      </select>
                    </label>
                  ))}
                </div>
                <p>
                  疲劳达到 80
                  或演练魂力不足时自动休整。演练使用首个魂技，无技能则淬体。瓶颈或阶段进度到达上限时暂停。
                  {book.settings["重要消息暂停"] ? "约定与来信也会暂停计划。" : "约定与来信不会暂停计划。"}
                </p>
                <div className="folio">
                  <select aria-label="计划时长" value={length} onChange={(e) => duration(+e.target.value)}>
                    {[7, 14, 30, 60, 90].map((n) => (
                      <option key={n} value={n}>
                        {n} 天
                      </option>
                    ))}
                  </select>
                  <button
                    onClick={() => {
                      try {
                        localStorage.setItem(templateKey, week);
                        report("已保存到本机");
                      } catch {
                        report("无法保存模板");
                      }
                    }}
                  >
                    保存模板
                  </button>
                  <button className="primary" onClick={() => useAction(planCommand(length, week))}>
                    填入行动栏
                  </button>
                </div>
              </>
            )}
          <Slot name={tab==="战局"?"battle":tab==="故人"?"people":"world"}/>
    </fieldset>
        )}
      </dialog>
    </>
  );
}

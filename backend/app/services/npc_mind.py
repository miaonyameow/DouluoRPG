"""Per-NPC knowledge, goals and directed relationships. All writes use the caller's transaction."""

from __future__ import annotations

import sqlite3
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

Kind = Literal["witnessed", "heard", "inferred", "unknown"]
LABELS = {"witnessed": "亲历", "heard": "听闻", "inferred": "推测", "unknown": "未知"}


class Insight(BaseModel):
    kind: Kind
    fact: str = Field(min_length=1, max_length=180)
    source: str = Field(max_length=250)
    turn: int
    date: str


class Step(BaseModel):
    activity: str = Field(min_length=1, max_length=80)
    days: int = Field(ge=1, le=365)


class Tie(BaseModel):
    target: str = Field(min_length=1, max_length=80)
    relation: str = Field(min_length=1, max_length=60)
    note: str = Field(default="", max_length=120)


class Mind(BaseModel):
    bond: dict[str, int] = Field(default_factory=dict)
    encounters: list[dict] = Field(default_factory=list)
    life: dict = Field(default_factory=dict)
    goal: str = Field(default="", max_length=120)
    steps: list[Step] = Field(default_factory=list, max_length=6)
    elapsed: int = 0
    ties: list[Tie] = Field(default_factory=list)
    knowledge: list[Insight] = Field(default_factory=list)

    def activity(self) -> str:
        remaining = self.elapsed
        for step in self.steps:
            if remaining < step.days:
                return step.activity
            remaining -= step.days
        return "本期日程已完成，正在安排下一步" if self.steps else ""

    def advance(self, days: int, turn: int, date: str) -> None:
        # Completing a scheduled period proves effort, not success or a level-up.
        end = 0
        for step in self.steps:
            end += step.days
            if self.elapsed < end <= self.elapsed + days:
                self.remember(
                    Insight(
                        kind="witnessed",
                        fact=f"已投入{step.days}天进行「{step.activity}」",
                        source=f"个人日程 · {self.goal}",
                        turn=turn,
                        date=date,
                    )
                )
        self.elapsed = min(end, self.elapsed + days)

    def remember(self, insight: Insight, *, manual: bool = False) -> None:
        old = next((item for item in self.knowledge if item.fact == insight.fact), None)
        if old:
            if not manual and (
                old.kind == insight.kind
                or (old.kind in ("witnessed", "unknown") and insight.kind != "witnessed")
                or (old.kind == "heard" and insight.kind == "inferred")
            ):
                return
            self.knowledge.remove(old)
        self.knowledge.insert(0, insight)
        # Rotate ambient news without displacing explicitly recorded knowledge.
        news = [item for item in self.knowledge if item.source.startswith("风闻报·")]
        for item in news[8:]:
            self.knowledge.remove(item)


class MindView(Mind):
    revision: int


class MindEdit(BaseModel):
    revision: int
    goal: str = Field(max_length=120)
    steps: list[Step] = Field(max_length=6)
    kind: Kind = "unknown"
    fact: str = Field(default="", max_length=180)
    forget: int | None = Field(default=None, ge=0)


def read_mind(row: sqlite3.Row) -> Mind:
    return Mind.model_validate_json(row["mind_json"] or "{}")


def persist(conn: sqlite3.Connection, row: sqlite3.Row, mind: Mind) -> None:
    raw = mind.model_dump_json()
    if raw != row["mind_json"] and (row["mind_json"] != "{}" or mind != Mind()):
        conn.execute(
            "UPDATE npcs SET mind_json=? WHERE id=? AND save_id=?", (raw, row["id"], row["save_id"])
        )


def apply_social(
    conn: sqlite3.Connection,
    save_id: int,
    proposals: list,
    *,
    day_delta: int,
    date: str,
    turn: int,
    narrative: str | None = None,
    scene: str = "",
    occupied: set[str] | None = None,
) -> None:
    """Advance existing plans before adopting new ones. Only scenes grant direct knowledge."""
    if day_delta <= 0 and not proposals and not narrative:
        return
    rows = conn.execute("SELECT * FROM npcs WHERE save_id=?", (save_id,)).fetchall()
    from app.services.living import load
    from app.services.lives import develop, options, revealed_power

    policy = options(load(conn, save_id))
    autonomous = policy["自主成长"]
    names = {r["name"] for r in rows}
    for row in rows:
        name = row["name"]
        if row["life_status"] == "dead":
            continue
        mind = read_mind(row)
        previous = mind.activity()
        if day_delta > 0 and row["life_status"] == "alive":
            if autonomous:
                develop(row, mind, day_delta, turn, date)
            mind.advance(day_delta, turn, date)
        for item in proposals if isinstance(proposals, list) else []:
            if not isinstance(item, dict) or item.get("name") != name:
                continue
            if narrative is not None:
                evidence = item.get("evidence")
                if (
                    not isinstance(evidence, str)
                    or not evidence.strip()
                    or name not in evidence
                    or evidence not in narrative
                    or len(evidence) > 220
                    or len(evidence.strip()) <= len(name)
                    or (row["current_location"] and scene and row["current_location"] != scene)
                ):
                    continue
                if autonomous and row["known_by_player"] and item.get("kind") == "witnessed":
                    from app.services.legacy import meet

                    meet(row, mind, date, scene)
                    power = revealed_power(row, mind)
                    if power != row["power_desc"]:
                        conn.execute("UPDATE npcs SET power_desc=? WHERE id=?", (power, row["id"]))
                if policy["多维关系"] and row["known_by_player"]:
                    from app.services.bonds import witness

                    witness(mind, item, date, turn)
                fact = item.get("fact")
                if isinstance(fact, str) and fact.strip():
                    try:
                        insight = Insight(
                            kind=item.get("kind"), fact=fact.strip(), source=evidence, turn=turn, date=date
                        )
                    except ValidationError:
                        continue
                    mind.remember(insight)
            # World simulation may introduce goals/ties, never global facts into a character's knowledge.
            if row["life_status"] == "alive" and (
                not mind.steps or mind.elapsed >= sum(s.days for s in mind.steps)
            ):
                try:
                    plan = Mind(goal=item.get("goal", ""), steps=item.get("steps", []))
                    if (
                        plan.goal.strip()
                        and plan.steps
                        and all(s.activity.strip() for s in plan.steps)
                        and (mind.goal != plan.goal or mind.steps != plan.steps)
                    ):
                        mind.goal, mind.steps, mind.elapsed = plan.goal, plan.steps, 0
                except ValidationError:
                    pass
            if isinstance(item.get("tie"), dict):
                try:
                    tie = Tie.model_validate(item["tie"])
                except ValidationError:
                    continue
                if tie.target in names and tie.target != name and tie.relation.strip():
                    mind.ties = [tie] + [r for r in mind.ties if r.target != tie.target]
        # Strict fallback for direct speech when the clerk omitted a witness record.
        if (
            policy["多维关系"]
            and row["known_by_player"]
            and scene
            and scene == row["current_location"]
            and narrative
            and not any(e["turn"] == turn for e in mind.encounters)
        ):
            import re

            quote = re.search(
                r"(?:^|[。！？\n])("
                + re.escape(name)
                + r"[^。！？\n]{0,22}(?:说|问|答|道|喊|笑|摇头)[：，:]?[“「][^”」\n]{1,110}[”」])",
                narrative,
            )
            if not quote and name in narrative and "你" in narrative:
                quote = re.search(
                    r"(?:^|[。！？\n])("
                    + re.escape(name)
                    + r"[^。！？\n]{0,35}(?:听完你的话|向你|对你|看着你|接过你)[^。！？\n]{0,60}[。！？])",
                    narrative,
                )
            if quote:
                from app.services.bonds import witness
                from app.services.legacy import meet

                witness(mind, dict(kind="witnessed", evidence=quote[1]), date, turn)
                meet(row, mind, date, scene)
        persist(conn, row, mind)
        if mind.activity() and mind.activity() != previous and name not in (occupied or set()):
            conn.execute(
                "UPDATE npcs SET current_activity=?, activity_updated_at=? WHERE id=?",
                (mind.activity(), date, row["id"]),
            )


def mindset_for_prompt(mind: Mind, query: str, social=True) -> str:
    lines = []
    if social:
        if mind.life.get("stance"):
            lines.append("主角对自己：" + mind.life["stance"])
        if mind.life.get("social"):
            lines.append("近期交往：" + mind.life["social"])
        for e in mind.life.get("strong", [])[:2]:
            lines.append("难忘：" + e["quote"])
    if social and mind.bond:
        from app.services.bonds import impressions

        lines.append("对主角态度：" + "、".join(impressions(mind)))
    if mind.life.get("reunion"):
        lines.append(mind.life["reunion"])
    if mind.life.get("study"):
        lines.append("曾败给主角，正在研究对策")
    if mind.life.get("ambition"):
        lines.append(
            f"人生志向 {mind.life['ambition']}，身份 {mind.life['career']}。有自身利益，可拒绝请求。"
        )
    if mind.life.get("last"):
        lines.append("自己的近况：" + mind.life["last"])
    if mind.goal or mind.steps:
        lines.append(f"个人目标 {mind.goal or '未定'}，日程 {mind.activity() or '未定'}")

    def priority(item: Insight):
        fact = item.fact
        related = any(fact[i : i + 2] in query for i in range(len(fact) - 1))
        return (related, item.kind == "unknown", not item.source.startswith("风闻报·"))

    for item in sorted(mind.knowledge, key=priority, reverse=True)[:4]:
        source = f"（来源 {item.source[:40]}）" if item.kind == "heard" else ""
        lines.append(f"[{LABELS[item.kind]} #{item.turn}] {item.fact}{source}")
    for tie in mind.ties[:3]:
        lines.append(f"对{tie.target}的关系 {tie.relation} {tie.note}")
    return " | ".join(lines)


def director_cast(rows: list[sqlite3.Row]) -> list[dict]:
    result = []
    for row in rows:
        mind = read_mind(row)
        result.append(
            {k: row[k] for k in ("name", "identity", "life_status", "current_location", "current_activity")}
            | {"personal_context": mindset_for_prompt(mind, "")}
        )
    return result

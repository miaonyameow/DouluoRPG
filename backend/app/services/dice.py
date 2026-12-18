"""Roll once before streaming. Do not hold a transaction while awaiting a model."""

import json
import secrets

from app.db import db_session
from app.services.revision import begin_checked

STATS = ("力量", "体魄", "敏捷", "精神", "悟性", "魅力")
GRADES = ("严重失败", "失败", "付出代价", "成功", "大成功", "卓越成功")


def die(sides=20):
    if sides not in (4, 6, 8, 10, 12, 20, 100):
        raise ValueError("不支持的骰面")
    return secrets.randbelow(sides) + 1


def grade(face, modifier, dc):
    diff = face + modifier - dc
    base = sum(diff >= n for n in (-9, -4, 0, 5, 10))
    return min(5, max(0, base + (face == 20) - (face == 1)))


def roll(stat, dc, bonuses, *, advantage=False, disadvantage=False, hidden=False):
    edge = int(bool(advantage)) - int(bool(disadvantage))
    faces = [die() for _ in range(1 + abs(edge))]
    face = (min if edge < 0 else max)(faces)
    bonus = sum(bonuses.values())
    level = grade(face, bonus, dc)
    return {
        "stat": stat,
        "dc": dc,
        "bonuses": bonuses,
        "faces": faces,
        "edge": edge,
        "face": face,
        "total": face + bonus,
        "grade": level,
        "outcome": GRADES[level],
        "hidden": hidden,
    }


def public(result):
    if not result or result.get("hidden"):
        return []
    if "faces" not in result:
        return [result["note"]]
    line = "天命骰 · " + result["stat"]
    edge = {0: "", 1: " 优势", -1: " 劣势"}[result["edge"]]
    bonus = " ".join(f"{k}{v:+}" for k, v in result["bonuses"].items() if v)
    faces = "/".join(map(str, result["faces"]))
    return [
        f"{line}{edge} D20 [{faces}] {bonus} → {result['total']} / DC {result['dc']} · {result['outcome']}"
    ] + ([result["note"]] if result.get("note") else [])


def reserve(sid, expected, turn, key, create):
    # Key includes action but excludes writing instructions and retry timing.
    with db_session() as conn:
        begin_checked(conn, sid, expected)
        row = conn.execute(
            "SELECT result FROM pending_checks WHERE save_id=? AND turn=? AND action=?", (sid, turn, key)
        ).fetchone()
        if row:
            return json.loads(row[0])
        result = create()
        conn.execute(
            "INSERT INTO pending_checks VALUES(?,?,?,?)",
            (sid, turn, key, json.dumps(result, ensure_ascii=False)),
        )
        return result


def chance(dc, bonus, edge=0):
    p = sum(grade(face, bonus, dc) >= 3 for face in range(1, 21)) / 20
    return round(100 * (p * p if edge < 0 else 1 - (1 - p) ** 2 if edge > 0 else p), 1)

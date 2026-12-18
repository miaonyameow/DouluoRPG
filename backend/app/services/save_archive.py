"""Portable single-campaign archives. Never copy profiles, global entries or executable SQL."""
from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
import tempfile
import zlib
from pathlib import Path

from fastapi import HTTPException

from app import db
from app.services.save_state import load_save_full_state
from app.services.settlement_jobs import pending
from app.services.snapshot_service import (
    SAVE_STATE_COLUMNS, _dump_rows, _table_columns, encode_v2_snapshot, is_v2_snapshot,
)

INVALID_DATA = (ValueError, KeyError, TypeError, AttributeError, RecursionError, OverflowError,
                zlib.error, sqlite3.IntegrityError)
FORMAT = "douluo-save-1"
MAX_BYTES = 64 * 1024 * 1024
MAX_EXPANDED = 96 * 1024 * 1024
HISTORY = ("npcs", "memory_summaries", "world_events", "butterfly_logs", "upcoming_forecasts", "worldbook_entries")
TABLES = ("characters", "director_outlines", *HISTORY, "messages")
SNAPSHOTS = ("state_snapshot_json", "opening_snapshot_json")


def dump(data) -> bytes:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def _at_turn(data, images, turn: int) -> None:
    """Rebuild the exported copy only. Never rewind the source, even transiently."""
    current = data["save"]["current_turn"]
    if turn == current:
        return
    image = next((item for msg, key, item in images if msg["turn_index"] == turn and
                  msg["role"] == "assistant" and msg["state_status"] == "done"
                  and key == "state_snapshot_json"), None)
    if image is None or turn < 1 or turn > current:
        raise HTTPException(409, "该回合已没有可用快照，请刷新命运树")
    data["save"].update(image["saves"])
    data["characters"][0].update(image["character"])
    if image["director_outline"] is not None:
        data["director_outlines"][0].update(image["director_outline"])
    else:
        data["director_outlines"] = []
    for table in HISTORY:
        data[table] = image[table]
    data["messages"] = [m for m in data["messages"] if m["turn_index"] <= turn]


def export_save(sid: int, *, turn: int | None = None, expected: int | None = None) -> bytes:
    with db.db_session() as conn:
        conn.execute("BEGIN")
        row = conn.execute("SELECT * FROM saves WHERE id=?", (sid,)).fetchone()
        if row is None:
            raise HTTPException(404, "存档不存在")
        if turn is not None:
            if row["revision"] != expected:
                raise HTTPException(409, "存档已变更，请刷新命运树")
            if conn.execute("""SELECT 1 FROM messages WHERE save_id=? AND role='assistant'
                               AND state_status!='done' LIMIT 1""", (sid,)).fetchone():
                raise HTTPException(409, "请先完成回合结算")
        if pending(conn, sid):
            raise HTTPException(409, "请先在书架补办当前回合的后续任务")
        data = {table: _dump_rows(conn, table, sid) for table in TABLES}
        data["save"] = dict(row)
        del data["save"]["active_preset_id"], data["save"]["revision"]
        # Do not rotate a good backup out for one this version cannot read.
        try:
            images = validate(conn, data)
            if turn is not None:
                _at_turn(data, images, turn)
        except INVALID_DATA as exc:
            raise HTTPException(422, "存档结构、历史快照或大小不符合本版要求，请备份完整数据库") from exc
    raw = dump({"format": FORMAT, "sha256": hashlib.sha256(dump(data)).hexdigest(), "data": data})
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "单档超过 64 MiB，请关闭游戏后备份完整数据库")
    return raw


def automatic_backup(sid: int, turn: int) -> None:
    """Rotate three independent copies beside the database. Never publish a partial file."""
    raw = export_save(sid)
    folder = db.DB_PATH.parent / "backups"
    folder.mkdir(exist_ok=True)
    target = folder / f"save-{sid}-{turn // 20 % 3 + 1}.json"
    file = tempfile.NamedTemporaryFile(dir=folder, delete=False)
    temp = Path(file.name)
    try:
        with file:
            file.write(raw)
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


def require(ok):
    if not ok:
        raise ValueError("Invalid campaign data")


def validate_row(row, columns):
    require(isinstance(row, dict) and row.keys() == columns)
    for key, val in row.items():
        require(val is None or type(val) in (str, int, float))
        if key.endswith("_json"):
            require(isinstance(json.loads(val), (dict, list)))
        if key == "living_json":
            data = json.loads(val)
            require(isinstance(data, dict))
            for section in ("log", "queue", "paper", "promises", "milestones", "civic","windows","cases","past","saved","relics"):
                records = data.get(section, [])
                require(isinstance(records, list) and all(isinstance(x, dict) for x in records))
            for item in data.get("queue", []):
                require(type(item.get("day")) is int and type(item.get("id")) is int)
                require(isinstance(item.get("kind"), str) and isinstance(item.get("text"), str))
            require(type(data.get("pulse",4)) is int and data.get("pulse",4) in (4,8,16))
            require(type(data.get("practice_carry",0)) is int and 0<=data.get("practice_carry",0)<10000)
            if "school" in data:
                require(isinstance(data["school"], dict))
                days = data["school"].get("practice_days", 0)
                require(type(days) is int and days in (0, 1))
            for e in data.get("windows",[]):
                require(all(type(e.get(k)) is int for k in ("id","day","until","priority")))
                require(e["until"]>=e["day"] and all(isinstance(e.get(k),str) for k in ("kind","town")))
            for key in ("groups","relief","battle"):
                require(isinstance(data.get(key,{}),dict))
            for e in data.get("queue",[]):
                require(type(e.get("gold",0)) is int and e.get("gold",0)>=0)
                if e["kind"]=="寄信":require(isinstance(e.get("sent"),str) and isinstance(e.get("name"),str))
            rules = data.get("settings", {})
            require(isinstance(rules, dict) and all(type(x) is bool for x in rules.values()))
        if key == "news_queue_json":
            queue = json.loads(val)
            require(isinstance(queue, list))
            for record in queue:
                require(isinstance(record["recipients"], list))
                require(record["day"] is None or type(record["day"]) is int)
                require(type(record["delivered"]) is bool)
                for name in ("id", "title", "location", "content", "source"):
                    require(isinstance(record["item"][name], str))
        if key == "id":
            require(type(val) is int and val > 0)


def validate(conn, data):
    """Check current schema and decode each history image with a shared expansion limit."""
    columns = {table: set(_table_columns(conn, table)) - {"save_id"} for table in TABLES}
    require(set(data) == {*TABLES, "save"})
    save = data["save"]
    save.setdefault("living_json","{}")
    validate_row(save, set(_table_columns(conn, "saves")) - {"active_preset_id", "revision"})
    require(type(save["current_turn"]) is int and save["current_turn"] >= 0)
    require(len(data["characters"]) == 1 and len(data["director_outlines"]) <= 1)
    for message in data["messages"]:
        require(isinstance(message.setdefault("favorite_text", ""), str))
        for field in ("check_json", "plans_json"):
            require(isinstance(json.loads(message.setdefault(field, "{}")), dict))
        receipt = json.loads(message.setdefault("journal_json", "[]"))
        require(isinstance(receipt, list) and all(isinstance(item, str) for item in receipt))
    for table in TABLES:
        validate_rows(data[table], columns[table])
    images = []
    budget = MAX_EXPANDED
    last_turn = 0
    awaiting_reply = False
    for message in data["messages"]:
        role = message["role"]
        require(role in ("user", "assistant"))
        require(message["turn_index"] == last_turn + 1)
        require(message["state_status"] in ("done", "failed", "pending"))
        if role == "assistant":
            require(awaiting_reply or last_turn == 0)
            awaiting_reply = False
            last_turn += 1
            require(message["state_status"] == "done" or last_turn == save["current_turn"])
        else:
            require(not awaiting_reply)
            awaiting_reply = True
        for field in SNAPSHOTS:
            envelope = json.loads(message[field])
            if envelope == {}:
                continue
            require(is_v2_snapshot(envelope))
            decoder = zlib.decompressobj()
            raw = decoder.decompress(base64.b64decode(envelope["z"], validate=True), budget + 1)
            budget -= len(raw)
            require(budget >= 0 and decoder.eof and not decoder.unused_data)
            image = json.loads(raw)
            require(image["source_save_id"] == save["id"])
            image["saves"].setdefault("living_json","{}")
            validate_row(image["saves"], set(SAVE_STATE_COLUMNS))
            before = role == "user" or field == "opening_snapshot_json"
            require(image["saves"]["current_turn"] == message["turn_index"] - int(before))
            validate_row(image["character"], columns["characters"] - {"id"})
            if image["director_outline"] is not None:
                validate_row(image["director_outline"], columns["director_outlines"] - {"id", "updated_at"})
            for table in HISTORY:
                validate_rows(image[table], columns[table])
            images.append((message, field, image))
    require(not awaiting_reply and last_turn == save["current_turn"])
    return images


def validate_rows(rows, columns):
    require(isinstance(rows, list))
    ids = set()
    for row in rows:
        validate_row(row, columns)
        require(row["id"] not in ids)
        ids.add(row["id"])


def remap(conn, data, images):
    # Snapshot-only records must also reserve IDs, even when a table is empty today.
    versions = [data, *(image for _, _, image in images)]
    for table in HISTORY:
        ids = sorted({row["id"] for version in versions for row in version[table]})
        if not ids:
            continue
        sequence = conn.execute("SELECT seq FROM sqlite_sequence WHERE name=?", (table,)).fetchone()
        base = sequence[0] if sequence else 0
        mapping = {key: base + i for i, key in enumerate(ids, 1)}
        if sequence:
            conn.execute("UPDATE sqlite_sequence SET seq=? WHERE name=?", (base + len(ids), table))
        else:
            conn.execute("INSERT INTO sqlite_sequence(name, seq) VALUES(?,?)", (table, len(ids)))
        for version in versions:
            if table == "npcs":
                save = version.get("save") or version["saves"]
                queue = json.loads(save["news_queue_json"])
                for record in queue:
                    record["recipients"] = [mapping[n] for n in record["recipients"] if n in mapping]
                save["news_queue_json"] = dump(queue).decode()
            for row in version[table]:
                row["id"] = mapping[row["id"]]
            if table == "butterfly_logs":
                replace_rumor_ids(version.get("save") or version["saves"], mapping)


def replace_rumor_ids(save, mapping):
    for field in ("news_queue_json", "rumors_json"):
        items = json.loads(save[field])
        for record in items:
            item = record["item"] if field == "news_queue_json" else record
            key = item.get("id", "")
            if key.startswith("r_bf_") and key[5:].isdigit() and int(key[5:]) in mapping:
                item["id"] = "r_bf_" + str(mapping[int(key[5:])])
        save[field] = dump(items).decode()


def insert(conn, table, row):
    # Keys have been matched exactly against the local PRAGMA schema.
    names = ",".join(f'"{key}"' for key in row)
    placeholders = ",".join("?" for _ in row)
    return conn.execute(f"INSERT INTO {table} ({names}) VALUES ({placeholders})", tuple(row.values())).lastrowid


def import_save(raw: bytes, *, branch: tuple[int, str, str, str] | None = None):
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "备份文件不能超过 64 MiB")
    try:
        archive = json.loads(raw)
        data = archive["data"]
        require(archive["format"] == FORMAT and hashlib.sha256(dump(data)).hexdigest() == archive["sha256"])
        with db.db_session() as conn:
            images = validate(conn, data)
            conn.execute("BEGIN IMMEDIATE")
            save = data["save"]
            del save["id"], save["updated_at"]
            save["name"] = branch[1] if branch else save["name"][:55] + "（导入）"
            sid = insert(conn, "saves", save)
            if branch:
                anchor_id, _, cover, note = branch
                if not conn.execute("SELECT id FROM story_anchors WHERE id=?", (anchor_id,)).fetchone():
                    raise HTTPException(409, "锚点已删除")
                conn.execute("INSERT INTO story_branches VALUES(?,?,?,?)", (sid, anchor_id, cover, note))
            remap(conn, data, images)
            for msg, field, image in images:
                image["source_save_id"] = sid
                msg[field] = dump(encode_v2_snapshot(image)).decode()
            for table in TABLES:
                for row in data[table]:
                    if table not in HISTORY:
                        del row["id"]
                    insert(conn, table, {**row, "save_id": sid})
            return load_save_full_state(conn, sid).save
    except INVALID_DATA as exc:
        raise HTTPException(422, "备份已损坏或格式不兼容，未导入任何内容") from exc

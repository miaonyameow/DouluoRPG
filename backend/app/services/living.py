"""Local per-save event inbox. No wall-clock simulation or remote calls."""

import json
from app.services.world_clock import ordinal


def load(conn, sid):
    data = json.loads(conn.execute("SELECT living_json FROM saves WHERE id=?", (sid,)).fetchone()[0])
    for k in ("queue", "log"):
        data.setdefault(k, [])
    return data


def save(conn, sid, data):
    if (
        data["queue"]
        or data["log"]
        or len(data) > 2
        or conn.execute("SELECT living_json FROM saves WHERE id=?", (sid,)).fetchone()[0] != "{}"
    ):
        data["log"] = data["log"][-100:]
        conn.execute(
            "UPDATE saves SET living_json=? WHERE id=?", (json.dumps(data, ensure_ascii=False), sid)
        )


def enqueue(data, day, kind, text, **extra):
    data["seq"] = data.get("seq", 0) + 1
    item = dict(id=data["seq"], day=day, kind=kind, text=text, **extra)
    data["queue"].append(item)
    data["queue"].sort(key=lambda e: (e["day"], e["id"]))
    return item


def deliver(data, today):
    due = [e for e in data["queue"] if e["day"] <= today]
    data["queue"] = [e for e in data["queue"] if e["day"] > today]
    for item in due:
        data["log"].append(item)
    return due


def tick(conn, sid, date, days, turn):
    data = load(conn, sid)
    today = ordinal(date)
    if today:
        from app.services.correspondence import process

        if days > 0:
            from app.services.world_clock import label
            from app.services.catalog_service import extract_year_from_date

            row = conn.execute("SELECT profile_json FROM characters WHERE save_id=?", (sid,)).fetchone()
            if row:
                profile = json.loads(row[0] or "{}")
                y = extract_year_from_date(date, "douluo_1")
                birth = profile.get("birth_year")
                if not birth and type(profile.get("age")) is int:
                    birth = extract_year_from_date(label(today - days), "douluo_1") - profile["age"]
                if type(birth) is int and birth > 0 and y >= birth and profile.get("age") != y - birth:
                    profile.update(age=y - birth, birth_year=birth)
                    conn.execute(
                        "UPDATE characters SET profile_json=? WHERE save_id=?",
                        (json.dumps(profile, ensure_ascii=False), sid),
                    )
        process(conn, sid, data, today, date, days, turn)
        from app.services.society import advance_groups

        advance_groups(data, days, date)
        from app.services import incidents

        place = conn.execute("SELECT current_location FROM saves WHERE id=?", (sid,)).fetchone()[0]
        from app.services import decisions

        incidents.progress(data, today, days, place)
        decisions.apply(conn, sid, data, turn)
        decisions.opportunities(conn, sid, data, today, days)
        from app.services.bonds import fellowship

        fellowship(conn, sid, data, today, days, place)
    save(conn, sid, data)


def commit(conn, sid, turn, patch, hero):
    data = load(conn, sid)
    from app.services.chronicle import capture

    capture(data, turn, hero, patch)
    from app.services import postoffice

    postoffice.capture(conn, sid, data, turn, patch, hero)
    from app.services import legacy

    legacy.track(data, turn, hero, patch.current_date or turn.state.save.current_date)
    if patch.event.get("情境") in ["日常", "潜入", "谈判", "危机", "探索", "实战"]:
        data["scene"] = patch.event["情境"]
    elif patch.scene_summary:
        data.pop("scene", None)
    r = turn.result
    from app.services import academy

    academy.commit(conn, sid, data, r, turn.state.save.current_date, turn.state.save.current_location)
    if r.get("kind") == "intervention":
        from app.services.incidents import commit as resolve

        resolve(data, r, turn.state.save.current_date)
    if r.get("kind") == "combat":
        from app.services.skirmish import aftermath

        aftermath(conn, sid, r)
        legacy.rival(conn, sid, r)
        data.update(battle=r["battle"], ended=r["ended"])
    elif data.get("ended") and patch.scene_summary:
        data.pop("ended", None)
    if r.get("kind") == "service":
        from app.services.society import commit as contribute

        contribute(data, r)
    if r.get("kind") == "inquiry":
        from app.services.inquiry import verify

        verify(data, r)
    if r.get("kind") == "routine":
        data["resume"] = r["resume"]
        data["practice_carry"] = r.get("carry", 0)
        data["plan_summary"] = dict(
            days=r["days"],
            date=r["date"],
            counts=r["counts"],
            gain=r["gain"],
            fatigue=r["fatigue"],
            mp=r["mp"],
            reason=r["outcome"],
        )
    save(conn, sid, data)


def view(conn, sid, data, state):
    from app.services.lives import options, PRESETS
    from app.services.bonds import people
    from app.services.gazette import edition
    from app.services.society import entries

    ripples = [
        dict(r)
        for r in conn.execute(
            """SELECT b.trigger_turn AS turn,b.world_truth AS text,
      (SELECT substr(m.content,1,120) FROM messages m WHERE m.save_id=b.save_id AND m.turn_index=b.trigger_turn
       AND m.role='user' LIMIT 1) AS action FROM butterfly_logs b WHERE b.save_id=? AND b.known_by_player=1
       ORDER BY b.id DESC LIMIT 40""",
            (sid,),
        )
    ]
    from app.services import incidents, academy

    from app.services.inquiry import view as cases

    return dict(
        summary=data.get("plan_summary"),
        pulse=data.get("pulse", 4),
        relics=data.get("relics", [])[::-1],
        cases=cases(data),
        campus=academy.menu(data, state.save.current_location),
        school=data.get("school"),
        incidents=incidents.view(data, state.save.current_date),
        past=data.get("past", [])[::-1],
        ripples=ripples,
        moments=data.get("milestones", [])[::-1],
        scene=data.get("scene", "自动"),
        battle=data.get("battle", {}),
        civic=data.get("civic", [])[::-1],
        groups=list(entries(data, state.save.current_location)),
        paper=edition(data),
        promises=[
            dict(e, due=e["day"] <= (ordinal(state.save.current_date) or 0))
            for e in data.get("promises", [])
        ],
        tokens=[t.name for t in state.character.categorized_inventory.tokens],
        saved=data.get("saved", []),
        outbox=[
            {k: e[k] for k in ("id", "date", "text", "name", "kind")}
            for e in data["queue"]
            if e["kind"] == "寄信"
        ],
        people=people(conn, sid, options(data)["多维关系"]),
        settings=options(data),
        presets=PRESETS,
        resume=data.get("resume", ""),
        date=state.save.current_date,
        log=data["log"][::-1][:30],
    )

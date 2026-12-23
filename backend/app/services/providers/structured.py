"""Use strict schemas only where the output is closed. MOD patch objects are open."""


def record(**properties):
    return dict(
        type="object", properties=properties, required=list(properties), additionalProperties=False
    )


def array(item):
    return dict(type="array", items=item)


text = {"type": "string"}
SCHEMAS = {
    "danmaku": record(comments=array(record(user=text, text=text, color=text))),
    "director": record(
        current_arc_title=text,
        arc_beats=array(record(beat=text, status={"type": "string", "enum": ["active", "todo"]})),
        long_term_threads=array(text),
    ),
    "probe": record(ok={"type": "boolean"}),
}


def output(profile):
    if not profile.output:
        return False, None
    mode = profile.extra_params.get("structured_output", "auto")
    if mode == "auto":
        mode = "schema" if profile.connection.protocol in ("vertex", "gemini") else "off"
    return mode in ("json", "schema"), SCHEMAS.get(profile.output) if mode == "schema" else None

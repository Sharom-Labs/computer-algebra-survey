"""Answers that aren't a formula, as one line of text for the result page."""


def described(a):
    kind = a["kind"]
    if kind == "digits":
        text = "; ".join(r.get("text") or (f"{r['low']} to {r['high']}" if "low" in r else r["why"]) for r in a["results"])
    elif kind == "numbers":
        text = ", ".join(a["scalar"])
    elif kind == "code":
        text = a["code"]
    elif kind == "plot":
        text = f"{len(a['lines'])} lines with {sum(map(len, a['lines']))} points, and {len(a['points'])} single points"
    elif kind == "interrupt":
        text = f"stops: {a['reaction']}; session: {a['session']}; memory: {a['memory']}"
    elif kind == "parallel":
        text = f"{a['how']}; uses several cores: {a['several_cores']}"
    elif kind == "sizes":
        text = "; ".join(f"{r['size']:,}: {r['answer'] if 'answer' in r else r['ended']}" for r in a["results"])
    elif kind == "saved":
        text = a["error"] or "opened"
    elif kind == "steps":
        text = f"{len(a['claims'])} steps"
    elif kind == "quantity":
        text = "a quantity in the unit that was asked for"
    elif kind == "refused":
        text = f"refused: {a['why']}"
    elif kind == "left":
        text = f"left as it is: {a['text']}"
    else:
        return a
    return {"shown": text[:2000], **a}

"""Checks of formulas of logic, and of conditions on letters.

logic        equal for every assignment of true and false; `letters`: how many are enough; `shape` conjunctive: a conjunction of clauses
assignments  all assignments that make the formulas true, or only `one`
condition    true at the same points as `value`; `points`: further ones to try
"""
import itertools

from check import found, outside, point_text, samples, tree
from evaluate import Undefined, Unknown, symbols, value
from expressions import show

HEADS = {
    "xor": (2, None, lambda *a: sum(map(bool, a)) % 2 == 1),
    "implies": (2, 2, lambda a, b: not a or bool(b)),
    "iff": (2, 2, lambda a, b: bool(a) == bool(b)),
}


def _logic(problem, check, goal, answer, points):
    """Equal for every assignment of true and false. The goal is `of`, or the formula in `value`."""
    want = tree(check["value"]) if "value" in check else goal["of"]
    got = answer["value"] if answer["kind"] == "value" else ["const", str(answer["value"]).lower()]
    names = sorted(symbols(want) | symbols(got))
    for p in itertools.product((False, True), repeat=len(names)):
        env = dict(zip(names, p))
        if bool(value(want, env)) != bool(value(got, env)):
            return found("no", correct_why="differs at " + ", ".join(f"{k} = {str(v).lower()}" for k, v in env.items()))
    letters = lambda e: 1 if isinstance(e, str) else sum(map(letters, e[1:])) if isinstance(e, list) and e[0] != "const" else 0
    if check.get("shape") == "conjunctive":
        letter = lambda e: isinstance(e, str) or isinstance(e, list) and e[0] == "not" and isinstance(e[1], str)
        clause = lambda e: letter(e) or isinstance(e, list) and e[0] == "or" and all(map(clause, e[1:]))
        conjunction = lambda e: clause(e) or isinstance(e, list) and e[0] == "and" and all(map(conjunction, e[1:]))
        if not conjunction(got):
            return found("yes", "some missing", complete_why="not a conjunction of clauses")
    most = check.get("letters")
    if most is not None and letters(got) > most:
        return found("yes", "some missing", complete_why=f"{letters(got)} literals, where {most} are enough")
    return found("yes", "every result", "none needed")


def _assignments(problem, check, goal, answer, points):
    """All assignments that make the formulas true, or one of them if `one`."""
    names = goal["unknowns"][1:]
    claim = lambda p: all(bool(value(c, dict(zip(names, p)))) for c in goal["equations"][1:])
    got = set()
    for c in answer["cases"]:
        for s in c.get("solutions", []):
            free = [u for u in names if s[u] == u]
            for bits in itertools.product((False, True), repeat=len(free)):
                env = dict(zip(free, bits))
                got.add(tuple(bool(value(s[u], env)) for u in names))
    for p in got:
        if not claim(p):
            return found("no", "not known", correct_why=", ".join(f"{u} = {str(x).lower()}" for u, x in zip(names, p)) + " doesn't satisfy it")
    want = next(filter(claim, itertools.product((False, True), repeat=len(names))), None) if check.get("one") else None
    if check.get("one"):
        return found("yes" if got or want is None else "no", "every result", "none needed", correct_why="" if got or want is None else "it can be satisfied")
    missing = next((p for p in itertools.product((False, True), repeat=len(names)) if claim(p) and p not in got), None)
    if missing:
        return found("yes" if got else "no", "some missing", correct_why="" if got else "it can be satisfied", complete_why="missing: " + ", ".join(f"{u} = {str(x).lower()}" for u, x in zip(names, missing)))
    return found("yes", "every result", "none needed")


def _condition(problem, check, goal, answer, points):
    """A condition on letters that is true at exactly the same points as `value`: 400 random ones, those in `points`,
    and points of the answer's own solutions, because random points never lie on a line or a curve."""
    want = tree(check["value"])
    if answer["kind"] == "solutions":
        cases = answer["cases"]
        if all("region" in c for c in cases):
            got = ["or", *(c["region"] for c in cases)]
        elif all(not c.get("solutions") and not c.get("families") for c in cases):
            got = ["const", "false"]
        else:
            got = ["or", *(["and", *(["eq", u, x] for u, x in s.items() if x != u), ["const", "true"]] for c in cases for s in c["solutions"])]
    else:
        got = ["const", str(answer["value"]).lower()] if answer["kind"] == "truth" else answer["value"]
    names = [u for u in problem["symbols"] if u in symbols(want) | symbols(got)]
    extra = [u for u in symbols(got) if u not in names] + [u for u in names if u in goal.get("variables", [])[1:]]
    if extra:
        raise Unknown(f"still contains {', '.join(extra)}")
    declared = {u: problem["symbols"][u] for u in names}
    some = [{u: value(tree(x), {}) for u, x in p.items()} for p in check.get("points", [])]

    def holds_at(e, p):
        try:
            return bool(value(e, p))
        except Undefined:
            return False
    drawn = samples({"assume": problem.get("assume", [])}, declared, 400, check.get("range"))
    for c in answer.get("cases", []):
        for row, p in itertools.product(c.get("solutions", []), drawn[:20]):
            try:
                if c.get("condition") is not None and not value(c["condition"], p):
                    continue
                q = {**p, **{u: value(x, p) for u, x in row.items() if u in names}}
            except (Undefined, KeyError):
                continue
            if not any(outside(q[u], declared[u]) for u in names if u in row) and not holds_at(want, q):
                return found("no", "not known", correct_why=f"{point_text(q, names)} doesn't belong to it")
    missing, hits = "", 0
    for p in [*some, *drawn]:
        a, b = holds_at(got, p), holds_at(want, p)
        hits += b
        if a and not b:
            return found("no", "not known", correct_why=f"{point_text(p, names)} doesn't belong to it")
        missing = missing or (f"{point_text(p, names)} is left out" if b and not a else "")
    if missing and got == ["const", "false"]:
        return found("no", "not known", correct_why=missing)
    return found("yes", "some missing" if missing else "every result", "none needed", complete_why=missing)


METHODS = {"logic": _logic, "assignments": _assignments, "condition": _condition}

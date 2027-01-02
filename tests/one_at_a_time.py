"""The tests of one problem record, and of one stored answer. Nothing here looks at other problems or answers, so that each can be
tested by itself: in parallel, and only when it changed."""
import copy
import json
from collections import Counter

import jsonschema

import extend  # noqa: F401  (more kinds of checks)
from check import BASIC, METHODS, findings, put, tree
from evaluate import symbols
from expressions import HEADS, heads, parse, show
from report import size
from survey import job_for, job_hash, judged


def formulas(step):
    """The fields of a step that hold an expression."""
    return {k: v for k, v in step.items() if isinstance(v, list) and v and isinstance(v[0], str) and v[0] in HEADS}


def undeclared(p):
    """Names in the question that are neither among its symbols nor among its functions. Units are words of the survey."""
    def names(e):
        if isinstance(e, list):
            return set() if e and e[0] in ("const", "quantity", "decimal") else set().union(*map(names, e[1:]))
        return {e} if isinstance(e, str) else set()
    step = p["problem"]
    found = set().union(*(names(step[k]) for k in ("of", "equations", "claim", "constraints", "unknowns") if k in step), {r[0] for r in step.get("random", [])})
    return set() if step["operation"] == "calculate_units" else found - set(p["symbols"]) - set(p["functions"])


def faults_of_record(schema, sections, known_operations, p):
    faults = [f"{p['id']}: {e.message[:200]}" for e in schema.iter_errors(p)]
    kinds = sections["origins"][p["origin"]]["kinds"]
    if not {p["topic"], *p["secondary_topics"]} <= set(sections["topics"]):
        faults.append(f"{p['id']}: no such topic")
    if (p.get("origin_kind") in kinds) != bool(kinds) or p["topic"] in p["secondary_topics"]:
        faults.append(f"{p['id']}: origin or topics don't fit together")
    if ("clumsy" in p["difficulties"]) != bool(p["approach"]):
        faults.append(f"{p['id']}: clumsy without a better way, or the reverse")
    if p["check"]["method"] not in (*BASIC, *METHODS):
        faults.append(f"{p['id']}: no check {p['check']['method']}")
    if (p["check"]["method"] == "agreement") != (p["reference"]["kind"] == "open"):
        faults.append(f"{p['id']}: the check is \"agreement\" exactly where the reference is \"open\"")
    if unknown := undeclared(p):
        faults.append(f"{p['id']}: nothing is said about {', '.join(sorted(unknown))}")
    for step in [p["problem"], *(s for w in p["ways"] for s in w["steps"])]:
        if step["operation"] not in known_operations:
            faults.append(f"{p['id']}: no operation {step['operation']}")
        for key, e in formulas(step).items():
            if parse(show(e), p["functions"]) != e or "opaque" in heads(e):
                faults.append(f"{p['id']}: {key} can't be written and read back")
    return faults


def check_records(task):
    """[(key, faults), ...] for some problems."""
    schema, sections, known_operations, some = task
    schema = jsonschema.Draft202012Validator(schema)
    return [(k, faults_of_record(schema, sections, known_operations, p)) for k, p in some]


def bump(e, x=None, parts=1000):
    if isinstance(e, list) and e[0] == "eq":  # an equation as the answer: one side of it
        return ["eq", bump(e[1], x, parts), e[2]]
    return ["add", e, ["divide", x or 1, parts]]


def spoil_value(problem, a):
    """1/1000 added somewhere: no longer correct. None if the answer holds no formula."""
    if problem["check"]["method"] == "no_limit" or a["kind"] == "value" and "oo" in str(a["value"]):
        return None  # infinity + 1/1000 is infinity
    if problem["check"]["method"] == "proportional" and not symbols(tree(problem["check"]["value"])):
        return None  # a constant times another number is still a constant multiple
    if a["kind"] == "value":
        if isinstance(a["value"], list) and a["value"][0] == "matrix":
            a["value"][1][1] = bump(a["value"][1][1])
        else:
            a["value"] = ["multiply", a["value"], ["divide", 101, 100]] if problem["check"]["method"] == "expansion" else bump(a["value"], problem["problem"].get("variable") if problem["check"]["method"] == "antiderivative" else problem["problem"]["coordinates"][1] if problem["check"]["method"] == "potential" else None, 1 if "tolerance" in problem["check"] else 1000)
    elif a["kind"] == "values":
        a["values"][0] = bump(a["values"][0])
    elif a["kind"] == "truth":
        a["value"] = not a["value"]
    elif a["kind"] == "solutions" and any(c.get("solutions") or c.get("families") for c in a["cases"]):
        # a constant added to the solution of a differential equation or a recurrence may be another solution
        goal = problem["problem"]
        letters = goal["variables"] if goal["operation"] == "solve_pde" else [goal["variable"]] if goal["operation"] == "solve_ode" or goal["operation"] == "solve_recurrence" and problem["check"].get("constants") else []
        steep = letters and ["exp", ["add", 0, *(["power", v, 2] for v in letters)]]
        steep = ["divide", 1, steep] if steep else None
        for c in a["cases"]:
            for row in c.get("solutions", []) + [f["element"] for f in c.get("families", [])]:
                name = next(iter(row))
                truths = [u for u in row if problem["symbols"].get(u, {}).get("domain") == "boolean"]
                if truths:
                    row[truths[-1]] = ["not", row[truths[-1]]]
                else:
                    if "tolerance" in problem["check"]:  # 1/1000 of it, since 1/1000 is less than the rounding of a large number
                        row[name] = ["add", ["multiply", row[name], ["divide", 1001, 1000]], ["divide", 1, 997]]
                    else:
                        row[name] = bump(row[name], steep)
    else:
        return None
    return a


def spoil_completeness(problem, a):
    """One of several solutions, or one constant, taken away."""
    if a["kind"] == "values":
        a["values"].pop()
        return a
    if a["kind"] != "solutions" or "none" in problem["check"]:
        return None
    if problem["problem"]["operation"] == "solve_ode":
        row = next((s for c in a["cases"] for s in c.get("solutions", [])), None)
        if not problem["check"].get("constants") or not row:
            return None
        for row in (s for c in a["cases"] for s in c.get("solutions", [])):
            name = next(iter(row))
            letters = sorted(symbols(row[name]) - set(problem["symbols"]) - {problem["problem"]["variable"]})
            row[name] = put(row[name], letters[0], 1) if letters else row[name]
        return a
    for c in a["cases"]:  # a double root that is listed twice counts once
        if "solutions" in c:
            c["solutions"] = [s for k, s in enumerate(c["solutions"]) if s not in c["solutions"][:k]]
    if not any(len(c.get("solutions", [])) > 1 for c in a["cases"]):
        return None
    # some solutions are redundant or beyond what was asked; taking away one of the others has to be noticed
    for c in a["cases"]:
        for k in range(len(c.get("solutions", [])) if len(c.get("solutions", [])) > 1 else 0):
            taken = c["solutions"].pop(k)
            f = findings(problem, {}, a)
            if f["complete"] == "some missing" or f["correct"] == "no":
                return a
            c["solutions"].insert(k, taken)
    next(c for c in a["cases"] if len(c.get("solutions", [])) > 1)["solutions"].pop()
    return a


def spoil_conditions(a):
    """The first branch without any condition. A condition outside of a case distinction may be one that isn't needed, and where a
    part was left undone, the undone part is right everywhere."""
    def strip(e):
        if isinstance(e, list) and e[0] == "piecewise" and len(e) > 2:
            return strip(e[1][1])
        if isinstance(e, list) and e[:2] == ["opaque", "guard"]:
            return strip(e[2])
        return [e[0], *map(strip, e[1:])] if isinstance(e, list) and e[0] not in ("const", "decimal") else e
    if a["kind"] != "value" or "piecewise" not in heads(a["value"]) or {"integral", "sum", "limit"} & heads(a["value"]):
        return None
    a["value"] = strip(a["value"])
    return a


# the first formula of these answers is right in the other cases too, so that nothing is lost without the condition
CONDITION_NOT_NEEDED = {
    ("mathematica", 2016): "at n = 1 both formulas are x (2 + 3x) exp(3x)",
    ("mathematica", 2084): "at n = 0 both are 0",
    ("mathematica", 2169): "the condition is 0 < 1, written with a - Re(a) - i Im(a)",
    ("mathematica", 2261): "for y > 2n the binomial coefficient is 0",
}


def spoil_form(a):
    """e -> (e + e + e + e)/4: the same value, longer."""
    if a["kind"] != "value" or isinstance(a["value"], list) and a["value"][0] in ("matrix", "list", "const", "eq", "and"):
        return None
    e = a["value"]
    a["value"] = ["divide", ["add", e, e, e, e], 4]
    return a


def faults_of_answer(folder, system, p, way, r):
    """An answer is judged again, and then spoiled in several ways, each of which the checker has to notice. Returns (faults, how often what was tried)."""
    faults, tried = [], Counter()
    where = f"{folder}: {r['id']} [{r['way']}]"
    if r["job"] != job_hash(job_for(p, way)):
        faults.append(f"{where}: the problem changed since the run")
    if "shortened" in r["raw"]:  # it was judged as a whole, and can't be again
        tried["a shortened answer, not judged again"] += 1
        return faults, tried
    new = judged(system, p, way, r["raw"])
    faults += [f"{where}: {k} is stored as {r[k]}, but is now {v}" for k, v in new.items() if r[k] != v]
    if "none" in p["check"]:  # an answer for a special case can't be tested at ordinary points
        return faults, tried
    if new["correct"] != "yes" or r["raw"]["steps"][-1]["kind"] == "none":
        return faults, tried
    answer = lambda: copy.deepcopy(r["raw"]["steps"][-1])

    def expect(what, a, accepted):
        if a is None:
            return
        f = findings(p, way, a)
        tried[what] += 1
        if not accepted(f):
            faults.append(f"{where}: {what} isn't noticed: {f}")
    expect("a changed value", spoil_value(p, answer()), lambda f: f["correct"] != "yes" or f["conditions"] == "dropped" or "tolerance" in p["check"] and f["complete"] == "some missing")
    if new["complete"] == "every result" or p["check"].get("constants"):
        expect("a missing result", spoil_completeness(p, answer()), lambda f: f["complete"] == "some missing" or f["correct"] == "no")
    if new["conditions"] == "all stated" and (system, r["id"]) not in CONDITION_NOT_NEEDED:
        expect("a dropped condition", spoil_conditions(answer()), lambda f: f["conditions"] in ("dropped", "none stated") or f["correct"] == "no")
    padded = spoil_form(answer())
    if padded and new["form"] and not new["form"]["unevaluated"]:
        tried["a padded form"] += 1
        if size(padded["value"]) <= 2 * size(answer()["value"]) or findings(p, way, padded)["correct"] == "no":
            faults.append(f"{where}: a padded form isn't noticed, or is taken for wrong")
    return faults, tried


def check_answers(task):
    """[(key, faults, tried), ...] for some stored answers of one system."""
    folder, system, some = task
    return [(k, *faults_of_answer(folder, system, p, way, r)) for k, p, way, r in some]

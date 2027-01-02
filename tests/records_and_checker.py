"""`survey.py check`: the records fit the schema, the checker notices spoiled answers, and stored reports can be repeated."""
import copy
import importlib.util
import json
import re
from collections import Counter

import jsonschema

import extend  # noqa: F401  (more kinds of checks)
from check import BASIC, METHODS, findings, put, tree
from evaluate import symbols, value
from expressions import HEADS, heads, parse, show
from mathematica_conversion import offline
from report import report, size
from survey import ROOT, edition_hash, job_for, job_hash, judged, load, operations, problems, stored_runs



def formulas(step):
    """The fields of a step that hold an expression."""
    return {k: v for k, v in step.items() if isinstance(v, list) and v and isinstance(v[0], str) and v[0] in HEADS}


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


def question(operation, check, symbols=None, **fields):
    step = {"operation": operation, **{k: parse(v) if isinstance(v, str) and k != "variable" else v for k, v in fields.items()}}
    return {"symbols": symbols or {}, "functions": [], "assume": [], "options": {}, "problem": step, "ways": [], "check": check}


def roots(*values):
    return {"kind": "solutions", "cases": [{"solutions": [{"x": parse(v)} for v in values], "complete": True}]}


QUADRATIC = question("solve", {"method": "solutions", "special": [{"a": "0", "known": [{"x": "-c/b"}]}]}, {**{k: {"domain": "real"} for k in "abc"}, "x": {"domain": "complex"}}, equations="[a*x^2 + b*x + c = 0]", unknowns="[x]")
# mistakes that the checker once let through: (what, question, answer, a field of the findings, what it has to be)
WHOLE = {u: {"domain": "integer"} for u in "kn"}
ONCE_MISSED = [
    *((f"whole numbers: {what}", question("solve", check, WHOLE, equations=f"[{e}]", unknowns="[k, n]"), {"kind": "solutions", "cases": [{"solutions": [{"k": parse(k), "n": parse(n)}], "complete": True}]}, field, wanted)
      for check in ({"method": "solutions"}, {"method": "integer_solutions", "infinite": True, "known": []})
      for what, e, k, n, field, wanted in (("a family that is whole for some letters", "2*k - 3*n = 1", "3*n/2 + 1/2", "n", "conditions", "dropped"), ("that family is right", "2*k - 3*n = 1", "3*n/2 + 1/2", "n", "correct", "yes"),
                                           ("a family that is never whole", "2*k - 2*n = 1", "n + 1/2", "n", "correct", "no"), ("a fraction", "2*k - 3*n = 1", "1/2", "0", "correct", "no"))),
    *((f"{what} x + y = 1", question("solve", {"method": "condition", "value": "x + y = 1", "points": [{"x": "0", "y": "1"}]}, {"x": {"domain": "real"}, "y": {"domain": "real"}}, equations="[x + y = 1]", unknowns="[x, y]"),
       {"kind": "solutions", "cases": [{"solutions": [{"x": parse(x), "y": "y"}], "complete": True}]}, "correct", wanted) for what, x, wanted in (("a line beside", "1 - y + 1/1000", "no"), ("the line", "1 - y", "yes"))),
    ("the last of 20 digits", question("compute", {"method": "equals", "value": "100000000000000000039"}, of="10^20 + 39"), {"kind": "value", "value": 100000000000000000038}, "correct", "no"),
    ("the last of 20 digits of a sum", question("sum", {"method": "computed"}, variable="k", of="10^20 + k", **{"from": "1", "to": "2"}), {"kind": "value", "value": parse("2*10^20 + 4")}, "correct", "no"),
    ("the right 20 digits", question("compute", {"method": "equals", "value": "100000000000000000039"}, of="10^20 + 39"), {"kind": "value", "value": parse("10^20 + 39")}, "correct", "yes"),
    *((f"a solution that isn't {sign or domain}", question("solve", {"method": "solutions", "known": [{"x": "2"}]}, {"x": {"domain": domain, **({"sign": sign} if sign else {})}}, equations=f"[{e} = 0]", unknowns="[x]"), roots("2", other), "correct", "no")
      for domain, sign, e, other in (("real", "nonnegative", "x^2 - x - 2", "-1"), ("natural", None, "x^2 - x - 2", "-1"), ("integer", None, "2*x^2 - 5*x + 2", "1/2"), ("complex", "nonzero", "x^2 - 2*x", "0"))),
    ("0 where nonnegative is asked", question("solve", {"method": "solutions", "known": [{"x": "2"}, {"x": "0"}]}, {"x": {"domain": "real", "sign": "nonnegative"}}, equations="[x^2 - 2*x = 0]", unknowns="[x]"), roots("2", "0"), "correct", "yes"),
    ("a formula that has no value for a = 0", QUADRATIC, roots("(-b + sqrt(b^2 - 4*a*c))/(2*a)", "(-b - sqrt(b^2 - 4*a*c))/(2*a)"), "conditions", "dropped"),
    ("a formula that holds for a = 0 too", QUADRATIC, {"kind": "solutions", "cases": [{**roots("-c/b")["cases"][0], "condition": parse("a = 0")}, roots("(-b + sqrt(b^2 - 4*a*c))/(2*a)", "(-b - sqrt(b^2 - 4*a*c))/(2*a)")["cases"][0]]}, "conditions", "all stated"),
]


def unfounded_assessments(sections, everything):
    """Every answer in words is one of the list, and rests on documentation and on problems of its own topic."""
    data, topic_of = json.loads((ROOT / "site/assessments.json").read_text()), {p["id"]: p["topic"] for p in everything}
    faults = [f"assessments.json: {e.json_path}: {e.message[:150]}" for e in jsonschema.Draft202012Validator(json.loads((ROOT / "schema/assessments.schema.json").read_text())).iter_errors(data)]
    answers = {t["topic"]: {x["key"] for x in t["answers"]} for t in data["topics"]}
    faults += [f"assessments.json: no topic {t}" for t in answers if t not in sections["topics"]]
    for system, entries in data["systems"].items():
        for topic, a in entries.items():
            where = f"assessments.json: {system}, {topic}"
            if topic not in answers or a["answer"] is not None and a["answer"] not in answers[topic]:
                faults.append(f"{where}: no such answer")
            if a["answer"] is not None and not (a["link"] and a["problems"]):
                faults.append(f"{where}: an answer without evidence")
            faults += [f"{where}: {i} isn't a problem of this topic" for i in a["problems"] if topic_of.get(i) != topic]
    return faults


def uneven_rows(everything):
    """In the written pages, the states of each system have to add up to the number of problems of the row, and each number is out of it."""
    page, faults, seen = (ROOT / "site/index.html").read_text(), [], 0
    systems = len(list(stored_runs()))
    for name, total, cells in re.findall(r'<tr class="(?:sub|topic|total)"><th scope="row"[^>]*>(.*?)</th><td>([\d,]+)</td>(.*?)</tr>', page):
        name, total, cells, seen = re.sub("<[^>]*>", "", name), int(total.replace(",", "")), cells.split("</td>")[:-1], seen + 1
        if len(cells) != systems:
            faults.append(f"{name}: {len(cells)} cells for {systems} systems")
        for cell in cells:
            states = {k: int(n) for k, n in re.findall(r"([a-z ]+): (\d+)", re.search(r'title="([^"]*)"', cell)[1])}
            shown = re.search(r'class="n">([\d,]+) of ([\d,]+) right', cell)
            widths = sum(int(n) for n in re.findall(r"flex:(\d+)", cell))
            if {sum(states.values()), widths, int(shown[2].replace(",", ""))} != {total} or int(shown[1].replace(",", "")) != states.get("right", 0):
                faults.append(f"{name}: {states} and a bar of {widths} for {total} problems")
    in_words = {t["topic"] for t in json.loads((ROOT / "site/assessments.json").read_text())["topics"]}
    if seen < len({p["topic"] for p in everything} - in_words):
        faults.append(f"only {seen} rows found on the page")
    data = json.loads(re.search(r'id="data">(.*?)</script>', (ROOT / "site/results.html").read_text(), re.S)[1])
    known = {"right", "partly", "wrong", "none", "wait", "gap", "check"}
    if len(data["problems"]) != len(everything) or any(len(p["stands"]) != systems or not set(p["stands"].values()) <= known for p in data["problems"]):
        faults.append("the results page doesn't have one state for each problem and system")
    return faults


def main():
    schema = jsonschema.Draft202012Validator(json.loads((ROOT / "schema/problem.schema.json").read_text()))
    sections = json.loads((ROOT / "schema/sections.json").read_text())
    known_operations, everything, faults = operations(), problems(), offline()
    for path in sorted((ROOT / "tests/areas").glob("*.py")):  # each has faults() -> [text, ...]
        spec = importlib.util.spec_from_file_location(f"test_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        faults += [f"{path.name}: {f}" for f in module.faults()]
    for p in everything:
        faults += [f"{p['id']}: {e.message[:200]}" for e in schema.iter_errors(p)]
        if not (ROOT / "problems" / p["topic"] / f"{p['id']}.json").exists():
            faults.append(f"{p['id']}: wrong folder or file name")
        kinds = sections["origins"][p["origin"]]["kinds"]
        if not {p["topic"], *p["secondary_topics"]} <= set(sections["topics"]):
            faults.append(f"{p['id']}: no such topic")
        if (p.get("origin_kind") in kinds) != bool(kinds) or p["topic"] in p["secondary_topics"]:
            faults.append(f"{p['id']}: origin or topics don't fit together")
        if ("clumsy" in p["difficulties"]) != bool(p["approach"]):
            faults.append(f"{p['id']}: clumsy without a better way, or the reverse")
        if p["check"]["method"] not in (*BASIC, *METHODS):
            faults.append(f"{p['id']}: no check {p['check']['method']}")
        for step in [p["problem"], *(s for w in p["ways"] for s in w["steps"])]:
            if step["operation"] not in known_operations:
                faults.append(f"{p['id']}: no operation {step['operation']}")
            for key, e in formulas(step).items():
                if parse(show(e), p["functions"]) != e or "opaque" in heads(e):
                    faults.append(f"{p['id']}: {key} can't be written and read back")
    for key in ("id", "name"):
        faults += [f"{key} used twice: {k}" for k, n in Counter(p[key] for p in everything).items() if n > 1]

    current, tried = {(p["id"], w["name"]): (p, w) for p in everything for w in p["ways"]}, Counter()
    for path in stored_runs():
        d = load(path)
        if d["edition_hash"] != edition_hash():
            faults.append(f"{path.name}: belongs to other problems, rules, or checker")
        faults += [f"{path.name}: {id} [{name}] is stored {n} times" for (id, name), n in Counter((r["id"], r["way"]) for r in d["results"]).items() if n > 1]
        for r in d["results"]:
            p, way = current[r["id"], r["way"]]
            where = f"{path.name}: {r['id']} [{r['way']}]"
            if r["job"] != job_hash(job_for(p, way)):
                faults.append(f"{where}: the problem changed since the run")
            new = judged(d["system"], p, way, r["raw"])
            faults += [f"{where}: {k} is stored as {r[k]}, but is now {v}" for k, v in new.items() if r[k] != v]
            if "none" in p["check"]:  # an answer for a special case can't be tested at ordinary points
                continue
            if new["correct"] != "yes" or r["raw"]["steps"][-1]["kind"] == "none":
                continue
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
            if new["conditions"] == "all stated" and (d["system"], r["id"]) not in CONDITION_NOT_NEEDED:
                expect("a dropped condition", spoil_conditions(answer()), lambda f: f["conditions"] in ("dropped", "none stated") or f["correct"] == "no")
            padded = spoil_form(answer())
            if padded and new["form"] and not new["form"]["unevaluated"]:
                tried["a padded form"] += 1
                if size(padded["value"]) <= 2 * size(answer()["value"]) or findings(p, way, padded)["correct"] == "no":
                    faults.append(f"{where}: a padded form isn't noticed, or is taken for wrong")
    for what, p, a, field, wanted in ONCE_MISSED:
        f = findings(p, {}, a)
        if f[field] != wanted:
            faults.append(f"{what}: {field} is {f[field]}, not {wanted}")
    refused = {"steps": [{"name": "s1", "kind": "refused", "why": "these units are of different kinds"}]}
    for id, wanted in ((4173, "says it can't"), (4166, "right")):  # the units fit together there, and don't here
        p = next(p for p in everything if p["id"] == id)
        if (got := report(p, p["ways"][0], refused)["summary"]) != wanted:
            faults.append(f"a refusal of {id} is judged: {got}, not {wanted}")
    for text, x, wanted in (("x = 0", "10^-14", False), ("x - 1 = 0", "1 + 10^-14", True), ("x^2 - 2 = 0", "sqrt(2)", True)):  # small, and rounded to 0
        if value(parse(text), {"x": value(parse(x), {})}) != wanted:
            faults.append(f"{text} at x = {x} isn't {wanted}")
    one = question("solve", {"method": "solutions"}, {"x": {"domain": "complex"}, "a": {"domain": "complex"}}, equations="[a*x = 1]", unknowns="[x]")
    cases = [{"condition": parse("a != 0"), "solutions": [], "complete": False}, {"condition": parse("a = 0"), "solutions": [], "complete": True}]
    if (got := report(one, {"name": "direct"}, {"steps": [{"name": "s1", "kind": "solutions", "cases": cases}]})["summary"]) != "partly answered":
        faults.append(f"a case left unsolved is judged: {got}")
    none = {"steps": [{"name": "s1", "kind": "solutions", "cases": [{"solutions": [], "complete": True}]}]}
    for why, wanted in ((None, "not supported yet"), ("for general values of the parameters", "right")):
        two = question("solve", {"method": "solutions", **({"none": why} if why else {})}, {k: {"domain": "complex"} for k in "xa"}, equations="[x = a, x = 1]", unknowns="[x]")
        if (got := report(two, {"name": "direct"}, none)["summary"]) != wanted:
            faults.append(f"no solution, and the record says {why}: {got}, not {wanted}")
    for factor, wanted in ((1, "right"), (2, "wrong")):  # terms of 10^300 that cancel
        steep = question("solve_ode", {"method": "ode", "constants": 1, "linear": True}, {"x": {"domain": "real"}}, equations=parse("[derivative(y(x), x, 1) = y(x)]", ["y"]), functions=["y"], variable="x")
        steep["functions"] = ["y"]
        answer_ = {"steps": [{"name": "s1", "kind": "solutions", "cases": [{"solutions": [{"y": parse(f"C1*10^300*exp({factor}*x)")}], "complete": True}]}]}
        if (got := report(steep, {"name": "direct"}, answer_)["summary"]) not in (wanted, "not confirmed yet"):
            faults.append(f"10^300*exp({factor}*x) for y' = y is judged: {got}, not {wanted}")
    for equations, wanted in (("[x = 2, y = 3]", "condition dropped"), ("[x = 2, y = 3, y = 1]", "wrong"), ("[x = 2, y = 3, y^2 = 9]", "condition dropped"), ("[x = 3, y = 3]", "wrong")):  # x = 2, and no word about y
        two = question("solve", {"method": "solutions", "none": "for general values of the parameters"}, {k: {"domain": "complex"} for k in "xy"}, equations=equations, unknowns="[x]")
        if (got := report(two, {"name": "direct"}, {"steps": [{"name": "s1", **roots("2")}]})["summary"]) != wanted:
            faults.append(f"x = 2 for {equations} is judged: {got}, not {wanted}")
    flat = question("solve_ode", {"method": "ode", "constants": 2, "linear": True}, {"x": {"domain": "real"}}, equations=parse("[derivative(y(x), x, 2) = y(x)]", ["y"]), functions=["y"], variable="x")
    flat["functions"] = ["y"]
    for text, wanted in (("C1*10^300*exp(x) + C2*10^-300*exp(-x)", "right"), ("C1*10^300*exp(x) + C2*10^-300*exp(x)", "results missing"), ("C1*exp(x) + C2*(sin(x)^2 + cos(x)^2 - 1)", "results missing")):
        answer_ = {"steps": [{"name": "s1", "kind": "solutions", "cases": [{"solutions": [{"y": parse(text)}], "complete": True}]}]}
        if (got := report(flat, {"name": "direct"}, answer_)["summary"]) != wanted:
            faults.append(f"{text} for y'' = y is judged: {got}, not {wanted}")
    faults += uneven_rows(everything) + unfounded_assessments(sections, everything)
    known = {"x + 1": 2, "-x": 1, "1/2": 1, "sqrt(x)": 2, "exp(-x^2)": 3, "2*sin(x)/3": 4, "1/x": 2}
    faults += [f"size of {k} is {size(tree(k))}, not {n}" for k, n in known.items() if size(tree(k)) != n]
    print(f"{len(everything)} problems, {sum(len(p['ways']) for p in everything)} ways, hash {edition_hash()}")
    for k, n in sorted(tried.items()):
        print(f"{n} times {k}")
    if faults:
        raise SystemExit("\n".join(faults))
    print("no faults")

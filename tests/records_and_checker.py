"""`survey.py check`: the records fit the schema, the checker refuses spoiled answers, and stored verdicts can be repeated."""
import copy
import json
from collections import Counter

import jsonschema

from check import judge
from expressions import heads, parse, show
from survey import ROOT, edition_hash, problems, result_files, shown, verdict

FORMULAS = ("of", "from", "to", "at", "claim", "equations", "unknowns", "start")


def bump(e, x=None):
    return ["add", e, ["divide", x or 1, 1000]]


def spoil(problem, answer):
    """The answer with 1/1000 added somewhere, or None if it holds no formula."""
    a = copy.deepcopy(answer)
    if problem["check"]["method"] == "no_limit":
        return None
    if a["kind"] == "value":
        if isinstance(a["value"], list) and a["value"][0] == "matrix":
            a["value"][1][1] = bump(a["value"][1][1])
        else:
            a["value"] = bump(a["value"], problem["problem"].get("variable") if problem["check"]["method"] == "antiderivative" else None)
    elif a["kind"] == "values":
        a["values"][0] = bump(a["values"][0])
    elif a["kind"] == "truth":
        a["value"] = not a["value"]
    elif a["kind"] == "solutions" and any(c.get("solutions") or c.get("families") for c in a["cases"]):
        for c in a["cases"]:
            for row in c.get("solutions", []) + [f["element"] for f in c.get("families", [])]:
                name = next(iter(row))
                row[name] = bump(row[name])
    else:
        return None
    return a


def main():
    schema = jsonschema.Draft202012Validator(json.loads((ROOT / "schema/problem.schema.json").read_text()))
    sections = json.loads((ROOT / "schema/sections.json").read_text())
    everything, faults = problems(), []
    for p in everything:
        faults += [f"{p['id']}: {e.message[:200]}" for e in schema.iter_errors(p)]
        if not (ROOT / "problems" / p["topic"] / f"{p['id']}.json").exists():
            faults.append(f"{p['id']}: wrong folder or file name")
        if p["topic"] not in sections["topics"] or not set(p["difficulties"]) <= set(sections["difficulties"]):
            faults.append(f"{p['id']}: unknown section")
        if ("clumsy" in p["difficulties"]) != bool(p["approach"]):
            faults.append(f"{p['id']}: clumsy without a better way, or the reverse")
        for step in [p["problem"], *(s for w in p["ways"] for s in w["steps"])]:
            for key in FORMULAS:
                if key in step and (parse(show(step[key]), p["functions"]) != step[key] or "opaque" in heads(step[key])):
                    faults.append(f"{p['id']}: {key} can't be written and read back")
    for key in ("id", "name"):
        faults += [f"{key} used twice: {k}" for k, n in Counter(p[key] for p in everything).items() if n > 1]

    by_id, spoiled = {p["id"]: p for p in everything}, Counter()
    for path in result_files():
        d = json.loads(path.read_text())
        if d["edition_hash"] != edition_hash():
            faults.append(f"{path.name}: belongs to other problems, rules, or checker")
        for r in d["results"]:
            p = by_id[r["id"]]
            way = next(w for w in p["ways"] if w["name"] == r["way"])
            v = verdict(p, way, r["raw"])
            if (v["verdict"], v["why"], shown(r["raw"])) != (r["verdict"], r["why"], r["answer"]):
                faults.append(f"{path.name}: {r['id']} [{r['way']}] is stored as {r['verdict']}, but judged {v['verdict']}")
            if v["verdict"] == "right":
                a = spoil(p, r["raw"]["steps"][-1])
                if a is None:
                    spoiled["right answers without a formula to spoil"] += 1
                    continue
                again = judge(p, way, a)["verdict"]
                spoiled[f"spoiled answers judged {again}"] += 1
                if again == "right":
                    faults.append(f"{path.name}: the checker accepts a spoiled answer to {r['id']} [{r['way']}]")
    print(f"{len(everything)} problems, {sum(len(p['ways']) for p in everything)} ways, hash {edition_hash()}")
    for k, n in sorted(spoiled.items()):
        print(f"{n} {k}")
    if faults:
        raise SystemExit("\n".join(faults))
    print("no faults")

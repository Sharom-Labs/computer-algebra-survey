"""`survey.py draft`: tries records that have no permanent id yet, together with right and spoiled answers written by hand.

Beside NAME.json there is NAME.answers.json: {"right": [answer, ...], "wrong": [answer, ...]}. An answer is a text such as
"x^2/2" (one expression), true or false, a list of solutions such as [{"x": "1"}, {"x": "-1"}], or what an adapter writes.
A right answer has to get the summary "right", a wrong one any other.
"""
import json
from pathlib import Path

import jsonschema

from check import tree
from expressions import heads, parse, show
from records_and_checker import FORMULAS
from report import report


def read(a):
    if isinstance(a, bool):
        return {"kind": "truth", "value": a}
    if isinstance(a, str):
        return {"kind": "value", "value": tree(a)}
    if isinstance(a, list):
        return {"kind": "solutions", "cases": [{"solutions": [{k: tree(v) for k, v in s.items()} for s in a], "complete": True}]}
    return a


def main(root, paths, folders):
    import extend
    for folder in folders:
        extend.load(folder)
    schema = jsonschema.Draft202012Validator(json.loads((root / "schema/problem.schema.json").read_text()))
    files, bad = [], 0
    for path in map(Path, paths):
        files += sorted(path.rglob("*.json")) if path.is_dir() else [path]
    files = [f for f in files if not f.name.endswith(".answers.json")]
    for file in files:
        p, faults = json.loads(file.read_text()), []
        faults += [f"{'/'.join(map(str, e.path))}: {e.message[:200]}" for e in schema.iter_errors({"id": 1, **p})]
        if not faults:
            for step in [p["problem"], *(s for w in p["ways"] for s in w["steps"])]:
                for key in FORMULAS:
                    if key in step and (parse(show(step[key]), p["functions"]) != step[key] or "opaque" in heads(step[key])):
                        faults.append(f"{key} can't be written and read back")
            tests = file.with_name(file.stem + ".answers.json")
            tests = json.loads(tests.read_text()) if tests.exists() else {}
            if not tests.get("right") or not tests.get("wrong"):
                faults.append("no right and wrong answers to try")
            for kind in ("right", "wrong"):
                for a in tests.get(kind, []):
                    r = report(p, p["ways"][0], {"steps": [read(a)]})
                    if (r["summary"] == "right") != (kind == "right"):
                        faults.append(f"the {kind} answer {json.dumps(a)[:120]} is judged: {r['summary']}; {'; '.join(r['notes'].values())[:200]}")
        bad += bool(faults)
        print(("FAULT " if faults else "ok    ") + str(file.name), *faults, sep="\n      " if faults else "")
    print(f"{len(files)} records, {bad} with faults")
    raise SystemExit(bool(bad))

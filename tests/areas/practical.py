"""Right and spoiled answers for every problem about practical features, in practical/ID.json: {"right": [answer, ...], "wrong": [answer, ...]}.

A right answer has to get the summary "right", a spoiled one any other.
"""
import json
from pathlib import Path

from report import report
from survey import problems


def faults():
    found, records = [], {p["id"]: p for p in problems()}
    for path in sorted(Path(__file__).with_suffix("").glob("*.json")):
        p = records.get(int(path.stem))
        if not p:
            found.append(f"{path.stem}: answers without a problem")
            continue
        answers = json.loads(path.read_text())
        if min(map(len, answers.values())) < 2:
            found.append(f"{path.stem}: too few answers to try")
        for kind, all_of_them in answers.items():
            for a in all_of_them:
                summary = report(p, p["ways"][0], {"steps": [a]})["summary"]
                if (summary == "right") != (kind == "right"):
                    found.append(f"{path.stem}: the {kind} answer {json.dumps(a)[:100]} is judged: {summary}")
    return found

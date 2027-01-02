"""Families of eigenvalues as DSolve writes them: {C[1] Cos[n Pi x], n in Integers && n >= 0 && k == n^2 Pi^2}"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def faults():
    sys.path.insert(0, str(ROOT / "systems" / "shared"))
    spec = importlib.util.spec_from_file_location("eigenvalues", ROOT / "systems" / "mathematica" / "areas" / "differential_equations.py")
    area = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(area)

    class Job:
        names = type("names", (), {"there": {"k": "sk", "x": "sx"}, "back": {"n": "n"}})
        reader = type("reader", (), {"read": staticmethod(lambda x: x)})
    step = {"parameter": "k", "functions": ["y"], "variable": "x"}
    rows = [(0, "natural"), (1, "positive")]
    out = []
    for low, kind in rows:
        answer = ["ConditionalExpression", "value", ["And", ["Element", "n", "Integers"], ["GreaterEqual", "n", low], ["Equal", "sk", "square"]]]
        tree = ["List", ["List", ["Rule", ["y", "sx"], answer]]]
        got = area.eigenfamilies(Job, step, {"tree": tree, "text": ""})
        if got != {"kind": "solutions", "cases": [{"solutions": [], "families": [{"element": {"k": "square", "y": "value"}, "parameters": {"n": kind}}], "complete": True}]}:
            out.append(f"{answer} is read as {got}")
    shifted = ["List", ["List", ["Rule", ["y", "sx"], ["ConditionalExpression", "value", ["And", ["Element", "n", "Integers"], ["Equal", ["Plus", 3, "sk"], "square"]]]]]]
    got = area.eigenfamilies(Job, step, {"tree": shifted, "text": ""})["cases"][0]["families"][0]["element"]["k"]
    if got != ["Plus", "square", ["Times", -1, 3]]:
        out.append(f"3 + k = square gives k = {got}")
    return out

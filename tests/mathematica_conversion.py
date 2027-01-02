"""Tests of the Mathematica adapter's conversion, both ways.

`offline()` is part of `survey.py check` and needs no kernel. With a kernel:
    python3 tests/mathematica_conversion.py [PATH OF THE KERNEL]
writes every function of the survey at several points in the Wolfram Language, lets the kernel evaluate it, and compares
the value with the checker's; then it reads the kernel's own symbolic output back and compares again.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "checker"), str(ROOT / "systems/mathematica"), str(ROOT / "systems/shared")]

import mpmath as mp  # noqa: E402

from adapter import HEADER, Job, program  # noqa: E402
from convert import HEADS, Names, Reader, write  # noqa: E402
from evaluate import same, value  # noqa: E402
from expressions import parse, show  # noqa: E402

X = "v00"
READ = [  # full form as nested lists, and what it has to become
    (["Plus", 1, ["Times", -1, X]], "1 + (-1)*x"), (["Power", "E", X], "exp(x)"), (["Power", X, ["Rational", 1, 2]], "sqrt(x)"), (["Real", "-1.5*^-7"], ["negate", ["decimal", "1.5e-7"]]),
    (["Complex", 0, 1], "0 + 1*i"), (["DirectedInfinity", -1], "-oo"), (["ProductLog", -1, X], "lambert_w(-1, x)"), (["ProductLog", X], "lambert_w(0, x)"), (["Log", 2, X], "log(x)/log(2)"),
    (["Inequality", 0, "Less", X, "LessEqual", 2], "0 < x and x <= 2"), (["Less", 0, X, 1], "0 < x and x < 1"), (["Gamma", 2, X], "gamma_upper(2, x)"),
    (["List", ["List", ["List", 1, X]]], "[[[1, x]]]"),
]


def row_job():
    step = {"name": "s", "operation": "solve", "equations": ["list", ["eq", ["sin", "x"], "a"]], "unknowns": ["list", "x"]}
    return Job({"problem": {"symbols": {"x": {"domain": "real"}, "a": {"domain": "real"}}}, "way": {"steps": [step]}}), step


def offline():
    """Faults as a list of texts."""
    names, faults = Names(["x"], ["f"]), []
    for form, text in READ:
        got, want = Reader(names).read(form), parse(text) if isinstance(text, str) else text
        if show(got) != show(want):
            faults.append(f"reads {form} as {show(got)}, not {text}")
    # conditions must survive
    got = Reader(names).read(["ConditionalExpression", X, ["Greater", X, 0]])
    if got != ["opaque", "guard", "x", ["gt", "x", 0]]:
        faults.append(f"loses the condition of a ConditionalExpression: {got}")
    got = Reader(names).read(["Piecewise", ["List", ["List", 1, ["Greater", X, 0]]], "Indeterminate"])
    if got != ["piecewise", ["list", 1, ["gt", "x", 0]]]:
        faults.append(f"gives a Piecewise a value where it has none: {got}")
    got = Reader(names).read(["Piecewise", ["List", ["List", 1, ["Greater", X, 0]]]])
    if got[-1] != ["list", 0, ["const", "true"]]:
        faults.append("forgets that a Piecewise without a default is 0 elsewhere")
    if Reader(names).read(["SomethingNew", X])[0] != "opaque":
        faults.append("guesses an unknown function")
    job, step = row_job()
    member = ["Plus", ["Times", 2, "Pi", ["C", 1]], ["ArcSin", "v01"]]
    tree = ["List", ["List", ["Rule", X, ["ConditionalExpression", member, ["And", ["Element", ["C", 1], "Integers"], ["LessEqual", -1, "v01", 1]]]]]]
    answer = job.answer(step, {"tree": tree, "text": ""})
    case = answer["cases"][0]
    if case["solutions"] or len(case["families"]) != 1 or case["families"][0]["parameters"] != {"C1": "integer"} or case["families"][0]["element"]["x"][:2] != ["opaque", "guard"]:
        faults.append(f"reads a family with a condition wrongly: {case}")
    return faults


TWO = {"lambert_w": [[0, "1/3"], [0, "2"], [-1, "-1/5"]], "polygamma": [[1, "2/3"], [2, "5/2"]], "polylog": [[2, "1/3"], [3, "-1/2"]], "gamma_upper": [["1/3", "2"]], "gamma_lower": [["1/3", "2"], ["5/2", "1/2"]], "binomial": [["7", "3"], ["5/2", "2"]],
       "elliptic_f": [["1/3", "1/4"]], "elliptic_e_incomplete": [["1/3", "1/4"]], "min": [["1/3", "-2"]], "max": [["1/3", "-2"]], "hyper": [["[1/2, 1/3]", "[3/2]", "1/4"], ["[1/3]", "[4/3]", "-2"], ["[]", "[3/2]", "-2"]],
       **{f: [["0", "3/2"], ["1/3", "2"], ["2", "7/3"]] for f in ("bessel_j", "bessel_y", "bessel_i", "bessel_k")}}
ONE = {"arcosh": ["5/2"], "li": ["5/2"], "log_gamma": ["5/2"], "gamma": ["5/2", "-3/2"], "digamma": ["5/2"], "factorial": ["5", "5/2"], "zeta": ["3", "-1/2"], "elliptic_k": ["1/3"], "elliptic_e": ["1/3"], "artanh": ["1/3", "-1/2"], "Ci": ["3/2"], "Chi": ["3/2"]}


def samples():
    """{head: [arguments, ...]} from SAMPLES in tests/areas/, for functions that don't take any real number."""
    sys.path.insert(0, str(ROOT))
    found = {}
    for path in sorted((ROOT / "tests/areas").glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"test_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        found.update(getattr(module, "SAMPLES", {}))
    return found


def expressions():
    import extend  # noqa: F401  (the values of the areas' functions)
    areas = samples()
    for head in [*HEADS, "gamma_lower", "elliptic_e_incomplete"]:
        if head in ("add", "multiply", "power", "subtract", "divide", "negate", "eq", "ne", "lt", "le", "gt", "ge", "and", "or", "not"):
            continue
        if head in areas:
            yield from ([head, *a] for a in areas[head])
            continue
        for a in TWO.get(head) or [[x] for x in ONE.get(head, ["1/3", "-2/3", "1/3 + 2*i/5"] if head not in ("real_cbrt", "heaviside", "floor", "ceiling", "sign") else ["1/3", "-7/3"])]:
            yield [head, *(parse(str(x)) for x in a)]
    for text in ("2 - 3 - 4", "2/3/4", "-2^2", "2^3^2", "(-8)^(1/3)", "1.25*3", "(1/2)^(-3)"):
        yield parse(text)
    yield ["piecewise", ["list", 1, ["lt", 2, 1]], ["list", 5, ["const", "true"]]]
    yield ["integral", ["power", "x", 2], "x", 0, 3]
    yield ["sum", ["power", "x", 2], "x", 1, 5]
    yield ["product", "x", "x", 1, 5]
    yield ["at", ["derivative", ["power", "x", 5], "x", 2], "x", 3]


def with_kernel(path):
    names, wanted = Names(["x"], []), list(expressions())
    lines = [HEADER] + [f'WriteString["stdout", "\\n@@[" <> With[{{a = N[{write(e, names)}, 30]}}, survey$tree[a]] <> "," <> With[{{a = {write(e, names)}}}, survey$tree[a]] <> "]\\n"];' for e in wanted]
    with tempfile.NamedTemporaryFile("w", suffix=".wl") as f:
        f.write("\n".join([*lines, "Exit[]"]))
        f.flush()
        out = subprocess.run(["nice", "-n", "10", program(path), "-noprompt", "-noinit", "-script", f.name], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=900).stdout
    got = [json.loads(x[2:]) for x in out.splitlines() if x.startswith("@@")]
    faults = [] if len(got) == len(wanted) else [f"{len(got)} answers for {len(wanted)} expressions"]
    for e, pair in zip(wanted, got):
        for what, tree in zip(("value", "symbolic form"), pair):
            try:
                ours, theirs = value(e, {}), value(Reader(names).read(tree), {})
                if not same(mp.mpmathify(theirs), mp.mpmathify(ours), 1e-20):
                    faults.append(f"{show(e)}: the checker has {mp.nstr(ours, 12)}, the kernel's {what} is {mp.nstr(theirs, 12)}")
            except Exception as error:
                faults.append(f"{show(e)}: {what}: {type(error).__name__}: {error}")
    print(f"{len(wanted)} expressions both ways")
    return faults


if __name__ == "__main__":
    found = offline() + with_kernel(sys.argv[1] if len(sys.argv) > 1 else None)
    print("\n".join(found) or "no faults")
    sys.exit(bool(found))

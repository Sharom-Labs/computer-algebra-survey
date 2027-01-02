"""Tests of the Maxima adapter's conversion, both ways.

`offline()` needs no Maxima. With Maxima:
    python3 tests/maxima_conversion.py --program [PATH OF MAXIMA]
writes every function of the survey at several points in Maxima's language, lets Maxima evaluate it, and compares the value with
the checker's; then it reads the symbolic output back and compares again. A function that Maxima has only as a name, without
numbers, is listed, and is no fault.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "checker"), str(ROOT / "systems/maxima"), str(ROOT / "systems/shared")]

import mpmath as mp  # noqa: E402

import adapter  # noqa: E402
from convert import HEADS, Names, Reader, write  # noqa: E402
from evaluate import same, value  # noqa: E402
from expressions import parse, show  # noqa: E402

WRITE = [  # an expression of the survey, and its text
    ("2 - (3 - 4)", "2 - (3 - 4)"), ("-x^2", "-x^2"), ("(-x)^2", "(-x)^2"), ("2^(3^2)", "2^(3^2)"), ("(x + 1)*(x - 1)/(2*x)", "(x + 1)*(x - 1)/(2*x)"), ("x - oo", "x - inf"), ("pi*i", "%pi*%i"),
]
READ = [  # the form that Maxima keeps inside, and what it has to become
    (["MPLUS", 1, ["MTIMES", -1, "$X"]], "1 + (-1)*x"), (["MEXPT", "$%E", "$X"], "exp(x)"), (["MEXPT", "$X", ["RAT", 1, 2]], "sqrt(x)"), (["Real", "-1.5d-7"], ["negate", ["decimal", "1.5e-7"]]),
    (["MEQUAL", "$X", "$%I"], "x = i"), (["MQAPPLY", ["Subscript", "$LI", 2], "$X"], "polylog(2, x)"), (["MQAPPLY", ["Subscript", "$PSI", 0], "$X"], "digamma(x)"), (["%LAMBERT_W", "$X"], "lambert_w(0, x)"), ("$MINF", "-oo"),
    (["MLIST", ["MLIST", 1, "$X"]], "[[1, x]]"),
]


def row_job(operation, **more):
    step = {"name": "s", "operation": operation, **more}
    return adapter.Job({"problem": {"symbols": {"x": {"domain": "real"}, "a": {"domain": "real", "sign": "positive"}}}, "way": {"steps": [step]}}), step


def offline():
    """Faults as a list of texts."""
    names, faults = Names(["x"], ["f"]), []
    for text, want in WRITE:
        if write(parse(text), names) != want:
            faults.append(f"writes {text} as {write(parse(text), names)}")
    for form, text in READ:
        got, want = Reader(names).read(form), parse(text) if isinstance(text, str) else text
        if show(got) != show(want):
            faults.append(f"reads {form} as {show(got)}, not {text}")
    if Reader(names).read(["$SOMETHING_NEW", "$X"])[0] != "opaque":
        faults.append("guesses an unknown function")
    got = Reader(names).read(["MCOND", ["MGREATERP", "$X", 0], 1, "true", "$UND"])
    if got != ["piecewise", ["list", 1, ["gt", "x", 0]]]:
        faults.append(f"gives a condition a value where it has none: {got}")
    if Names(["Beta", "x"], []).there["Beta"] == "Beta":
        faults.append("lets a symbol of the problem be a function of Maxima")
    job, step = row_job("integrate", of=["divide", 1, ["power", "x", "a"]], variable="x")
    if job.before() != ["assume(a > 0)"] or job.calls["s"] != "integrate(1/x^a, x)":
        faults.append(f"asks wrongly: {job.before()} {job.calls}")
    why = job.answer(step, {"said": ["Is a - 1 positive, negative or zero?", "-- an error."]})["why"]
    if not why.startswith("can't decide: asks"):
        faults.append(f"doesn't see a question: {why}")
    if "/tmp" in adapter.clean("error in /private/tmp/abc/job.mac") or adapter.clean("result=a/1.0d14/(b+c)") != "result=a/1.0d14/(b+c)":
        faults.append("keeps a place on this machine, or takes a division for one")
    return faults


ONE = {"arcosh": ["5/2"], "li": ["5/2"], "log_gamma": ["5/2"], "gamma": ["5/2", "-3/2"], "digamma": ["5/2"], "factorial": ["5", "5/2"], "zeta": ["3", "-1/2"], "elliptic_k": ["1/3"], "elliptic_e": ["1/3"], "artanh": ["1/3", "-1/2"], "Ci": ["3/2"], "Chi": ["3/2"],
       **{f: ["1/3", "-7/3"] for f in ("real_cbrt", "heaviside", "floor", "ceiling", "sign")}}
TWO = {"lambert_w": [["0", "1/3"], ["0", "2"], ["-1", "-1/5"]], "polygamma": [["1", "2/3"], ["2", "5/2"]], "polylog": [["2", "1/3"], ["3", "-1/2"]], "gamma_upper": [["1/3", "2"]], "gamma_lower": [["1/3", "2"], ["5/2", "1/2"]], "binomial": [["7", "3"], ["5/2", "2"]],
       "elliptic_f": [["1/3", "1/4"]], "elliptic_e_incomplete": [["1/3", "1/4"]], "min": [["1/3", "-2"]], "max": [["1/3", "-2"]], "hyper": [["[1/2, 1/3]", "[3/2]", "1/4"], ["[1/3]", "[4/3]", "-2"], ["[]", "[3/2]", "-2"]],
       **{f: [["0", "3/2"], ["1/3", "2"], ["2", "7/3"]] for f in ("bessel_j", "bessel_y", "bessel_i", "bessel_k")}}


def samples():
    """{head: [arguments, ...]} from SAMPLES in tests/areas/, in a process of its own, because every system has its own module `convert`"""
    code = "import json, mathematica_conversion; print(json.dumps(mathematica_conversion.samples()))"
    return json.loads(subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT / "tests", capture_output=True, text=True, check=True).stdout)


def expressions():
    import extend  # noqa: F401  (the values of the areas' functions)
    areas = samples()
    for head in dict.fromkeys([*HEADS, *adapter.convert.WRITE, "real_cbrt", "heaviside", "lambert_w", "digamma", "polygamma", "polylog"]):
        if head in areas:
            yield from ([head, *a] for a in areas[head])
        elif head in TWO or head in HEADS or head in ONE:
            for a in TWO.get(head) or [[x] for x in ONE.get(head, ["1/3", "-2/3", "1/3 + 2*i/5"])]:
                yield [head, *(parse(x) for x in a)]
    for text in ("2 - 3 - 4", "2/3/4", "-2^2", "2^3^2", "1.25*3", "(1/2)^(-3)", "(2 - 5)*(3/(4*5))", "-(2 - 5)^3"):
        yield parse(text)
    yield ["piecewise", ["list", 1, ["lt", 2, 1]], ["list", 5, ["const", "true"]]]
    yield ["integral", ["power", "x", 2], "x", 0, 3]
    yield ["sum", ["power", "x", 2], "x", 1, 5]
    yield ["product", "x", "x", 1, 5]
    yield ["at", ["derivative", ["power", "x", 5], "x", 2], "x", 3]


def with_maxima(path):
    names, wanted = Names(["x"], []), list(expressions())
    lines = ["display2d: false", "fpprec: 30"]
    for k, e in enumerate(wanted):
        lines += ['survey_start("x")', f'survey_end("{k} value", errcatch(rectform(bfloat({write(e, names)}))))', f'survey_end("{k} symbolic form", errcatch({write(e, names)}))']
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "test.mac"
        file.write_text("$\n".join([*lines, "quit()"]) + "$\n")
        adapter.os.environ["SURVEY_PROGRAM"] = path or ""
        child = adapter.kernel(folder, 600, file)
        got = {d["name"]: d for d, _ in adapter.read(child) if d and "name" in d}
        child.wait()
    faults, only = [] if len(got) == 2 * len(wanted) else [f"{len(got)} answers for {len(wanted)} expressions"], []
    for key, d in got.items():
        k, what = key.split(" ", 1)
        e = wanted[int(k)]
        try:
            tree = Reader(names).read(d["tree"])
            ours, theirs = value(e, {}), value(tree, {})
            if not same(mp.mpmathify(theirs), mp.mpmathify(ours), 1e-14):
                faults.append(f"{show(e)}: the checker has {mp.nstr(ours, 12)}, Maxima's {what} is {mp.nstr(theirs, 12)}: {d['text'][:80]}")
        except Exception as error:
            only.append(f"{show(e)}: {what}: {d.get('text', 'an error')[:80]} ({type(error).__name__}: {str(error)[:80]})")
    print(f"{len(wanted)} expressions both ways\nnot evaluated:\n  " + "\n  ".join(only))
    return faults


if __name__ == "__main__":
    found = offline() + (with_maxima(sys.argv[2] if len(sys.argv) > 2 else None) if "--program" in sys.argv else [])
    print("\n".join(found) or "no faults")
    sys.exit(bool(found))

"""Tests of the FriCAS adapter's conversion, both ways.

`offline()` needs no FriCAS. With FriCAS:
    python3 tests/fricas_conversion.py --program [PATH OF FRICAS]
writes every function of the survey at several points in FriCAS's language, lets FriCAS evaluate it, and compares the value with the
checker's; then it reads the symbolic output back and compares again. What FriCAS doesn't evaluate is listed, and is no fault.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "checker"), str(ROOT / "systems/fricas"), str(ROOT / "systems/shared")]

import mpmath as mp  # noqa: E402

import adapter  # noqa: E402
from convert import HEADS, Names, Reader, linear, parse as form, write  # noqa: E402
from evaluate import same, value  # noqa: E402
from expressions import parse, show  # noqa: E402

WRITE = [("2 - (3 - 4)", "2 - (3 - 4)"), ("-x^2", "-x^2"), ("(-x)^2", "(-x)^2"), ("(x + 1)*(x - 1)/(2*x)", "(x + 1)*(x - 1)/(2*x)"), ("pi*i", "%pi*%i")]
READ = [  # a printed InputForm, and what it has to become
    ("(+ (* - 1 x) 1)", "(-1)*x + 1"), ("(exp x)", "exp(x)"), ("(^ x (/ 1 2))", "sqrt(x)"), ("(complex 0 1)", "0 + 1*i"), ("(equation x (* 2 (pi)))", "x = 2*pi"), ("(dilog x)", "polylog(2, 1 - x)"),
    ("(D (D (f x) (:: x Symbol)) (:: x Symbol))", ["partial", "f", ["list", 2], "x"]), ("(eval (D (f %Z) (:: %Z Symbol)) (:: %Z Symbol) 0)", ["partial", "f", ["list", 1], 0]), ("(construct (plusInfinity) (minusInfinity))", "[oo, -oo]"),
]


def offline():
    """Faults as a list of texts."""
    names, faults = Names(["x"], ["f"]), []
    for text, want in WRITE:
        if write(parse(text), names) != want:
            faults.append(f"writes {text} as {write(parse(text), names)}")
    for text, want in READ:
        got, want = Reader(names).read(form(text)), parse(want) if isinstance(want, str) else want
        if show(got) != show(want):
            faults.append(f"reads {text} as {show(got)}")
    if Reader(names).read(form("(somethingNew x)"))[0] != "opaque":
        faults.append("guesses an unknown function")
    if linear(form("(/ (+ x (* - 1 y)) (* 2 (sin x)))")) != "(x - y)/(2*sin(x))":
        faults.append(f"shows an answer wrongly: {linear(form('(/ (+ x (* - 1 y)) (* 2 (sin x)))'))}")
    step = {"name": "s", "operation": "integrate", "of": ["exp", ["negate", ["power", "x", 2]]], "variable": "x", "from": 0, "to": ["const", "oo"]}
    job = adapter.Job({"problem": {"symbols": {"x": {"domain": "real"}}}, "way": {"steps": [step]}})
    if job.calls["s"][0] != "integrate((exp(-x^2))::EXPR(INT), x = 0..%plusInfinity)" and job.calls["s"][0] != "integrate(exp(-x^2)::EXPR(INT), x = 0..%plusInfinity)":
        faults.append(f"asks wrongly: {job.calls['s'][0]}")
    for said, parts, start in ((["some message"], {"all": "zzresults"}, "FriCAS's error"), ([], {"all": ["String", "failed"]}, "unsolved"), ([], {"all": ["String", "potentialPole"]}, "can't decide")):
        why = job.answer(step, {"said": said, "parts": parts, "text": "", "made": not said}).get("why", "")
        if not why.startswith(start):
            faults.append(f"reads {parts} as {why}")
    return faults


ONE = {"arcosh": ["5/2"], "li": ["5/2"], "gamma": ["5/2", "-3/2"], "digamma": ["5/2"], "factorial": ["5"], "zeta": ["3", "-1/2"], "elliptic_k": ["1/3"], "elliptic_e": ["1/3"], "artanh": ["1/3", "-1/2"], "Ci": ["3/2"], "Chi": ["3/2"],
       **{f: ["1/3", "-7/3"] for f in ("heaviside", "floor", "ceiling", "sign")}}
TWO = {"lambert_w": [["0", "1/3"], ["0", "2"]], "polygamma": [["1", "2/3"], ["2", "5/2"]], "polylog": [["2", "1/3"], ["3", "-1/2"]], "gamma_upper": [["1/3", "2"]], "binomial": [["7", "3"]],
       "hyper": [["[1/2, 1/3]", "[3/2]", "1/4"], ["[1/3]", "[4/3]", "-2"]], **{f: [["0", "3/2"], ["1/3", "2"], ["2", "7/3"]] for f in ("bessel_j", "bessel_y", "bessel_i", "bessel_k")}}


def expressions():
    import extend  # noqa: F401  (the values of the areas' functions)
    code = "import json, mathematica_conversion; print(json.dumps(mathematica_conversion.samples()))"  # in a process of its own, because every system has its own module `convert`
    areas = json.loads(subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT / "tests", capture_output=True, text=True, check=True).stdout)
    for head in dict.fromkeys([*HEADS, *adapter.convert.WRITE, "erfc", "lambert_w"]):
        if head in areas:
            yield from ([head, *a] for a in areas[head])
        elif head in TWO or head in HEADS or head in ONE:
            for a in TWO.get(head) or [[x] for x in ONE.get(head, ["1/3", "-2/3", "1/3 + 2*i/5"])]:
                yield [head, *(parse(x) for x in a)]
    for text in ("2 - 3 - 4", "2/3/4", "-2^2", "2^3^2", "1.25*3", "(1/2)^(-3)", "(2 - 5)*(3/(4*5))", "-(2 - 5)^3"):
        yield parse(text)
    yield ["integral", ["power", "x", 2], "x", 0, 3]
    yield ["sum", ["power", "x", 2], "x", 1, 5]
    yield ["product", "x", "x", 1, 5]
    yield ["at", ["derivative", ["power", "x", 5], "x", 2], "x", 3]


def with_fricas(path):
    names, wanted = Names(["x"], []), []
    lines = list(adapter.QUIET)
    for e in expressions():
        try:
            text = write(e, names)
        except (NotImplementedError, adapter.area_files.NotOffered):
            continue
        k = len(wanted)
        lines += [f"zzv{k} := {text};", f')lisp (format t "~%@@said {k} 0~%")', f"convert(zzv{k})@InputForm", f')lisp (format t "~%@@symbolic {k} 0~%")', f"convert({'complexNumeric' if '%i' in text else 'numeric'}(zzv{k}, 25))@InputForm", f')lisp (format t "~%@@value {k} 0~%")']
        wanted.append(e)
    with tempfile.TemporaryDirectory() as folder:
        adapter.os.environ["SURVEY_PROGRAM"] = path or ""
        child = adapter.kernel(folder, 600, "\n".join(lines) + "\n")
        got = [(mark[0], int(mark[1]), lines) for mark, lines in adapter.read(child) if len(mark) == 3]
        child.wait()
    faults, only = [] if len(got) == 3 * len(wanted) else [f"{len(got)} marks for {len(wanted)} expressions"], []
    for what, k, lines in got:
        if what == "said":
            continue
        e, tree = wanted[k], adapter.form_of(lines)
        try:
            ours, theirs = value(e, {}), value(Reader(names).read(tree), {})
            if not same(mp.mpmathify(theirs), mp.mpmathify(ours), 1e-12):
                faults.append(f"{show(e)}: the checker has {mp.nstr(ours, 12)}, FriCAS's {what} form is {mp.nstr(theirs, 12)}: {write(e, names)}: {str(tree)[:80]}")
        except Exception as error:
            only.append(f"{show(e)}: {what}: {write(e, names)}: {str(tree)[:80]} ({type(error).__name__}: {str(error)[:60]})")
    print(f"{len(wanted)} expressions both ways\nnot evaluated:\n  " + "\n  ".join(only))
    return faults


if __name__ == "__main__":
    found = offline() + (with_fricas(sys.argv[2] if len(sys.argv) > 2 else None) if "--program" in sys.argv else [])
    print("\n".join(found) or "no faults")
    sys.exit(bool(found))

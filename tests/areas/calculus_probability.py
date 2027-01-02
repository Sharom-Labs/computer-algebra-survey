"""Calculus and probability: a right and a wrong answer for each kind of check, mistakes of the checker that were repaired, and the
reading of forms that only these problems need."""
import importlib.util
from pathlib import Path

from check import findings
from convert import Names
from expressions import parse, show
from report import report

ROOT = Path(__file__).resolve().parent.parent.parent
REAL = {"domain": "real"}


def question(method, step, functions=(), letters="x", **check):
    tree = lambda v: parse(v, functions) if isinstance(v, str) else v
    step = {k: v if k in ("operation", "variable", "side") else tree(v) for k, v in step.items()}
    return {"symbols": {s: REAL for s in letters}, "functions": list(functions), "assume": [], "options": {}, "problem": step, "ways": [], "check": {"method": method, **check}}


TINY = question("same_digits", {"operation": "integrate", "of": "exp(-x^2)*cos(20*x)", "variable": "x", "from": "0", "to": "oo"}, value="sqrt(pi)*exp(-100)/2")
FAR = question("expansion", {"operation": "asymptotic_expansion", "of": "sqrt(x^2 + x) - x", "variable": "x", "at": "oo", "terms": 2}, value="1/2 - 1/(8*x)", last="1/x")
CHAIN = question("equals_functions", {"operation": "differentiate", "of": "f(x^2)", "variable": "x"}, ("f",), value="2*x*partial(f, [1], x^2)")
WAVE = question("same_equations", {"operation": "euler_lagrange", "of": "derivative(y(x), x, 1)^2/2 - y(x)^2", "functions": ["y"], "variable": "x"}, ("y",), value="partial(y, [2], x) + 2*y(x) = 0", order=2)
ENDLESS = question("equals", {"operation": "integrate", "of": "1/x", "variable": "x", "from": "1", "to": "oo"}, value="oo")
NOWHERE = question("no_limit", {"operation": "integrate", "of": "sin(x)", "variable": "x", "from": "0", "to": "oo"})
STEP = question("equals", {"operation": "compute", "of": "heaviside(x)"}, value="heaviside(x)")
CUBES = question("computed", {"operation": "sum", "of": "1/(k^2 + 1)", "variable": "k", "from": "1", "to": "oo"}, letters="k")
ANSWERS = [  # question, right answers, wrong answers
    (TINY, ["sqrt(pi)/(2*exp(100))"], ["0"]), (FAR, ["1/2 - 1/(8*x) + 1/(16*x^2)"], ["1/2", "1/2 + 1/(8*x)"]),
    (CHAIN, ["partial(f, [1], x^2)*(x + x)"], ["partial(f, [1], x^2)", "2*x*partial(f, [1], x)", "2*x*f(x^2)"]),
    (WAVE, ["-partial(y, [2], x)/2 = y(x)"], ["partial(y, [2], x) = 2*y(x)", "y(x) = 0"]),
    (ENDLESS, ["oo", {"kind": "none", "why": "does not converge"}], ["-oo", "1", {"kind": "none", "why": "the limit does not exist"}]),
    (NOWHERE, [{"kind": "none", "why": "does not converge"}, {"kind": "none", "why": "the integral does not exist"}], ["1", {"kind": "none", "why": "unsolved: it"}]),
    (STEP, ["heaviside(x, 1/2)", "heaviside(x, 0)"], ["heaviside(-x, 1/2)"]),
    (CUBES, ["(pi*coth(pi) - 1)/2"], ["(pi*coth(pi) + 1)/2"]),
]
KERNEL = [  # full form of the kernel, and what it has to become
    ([[["Derivative", 1, 0], "f00"], "v00", 3], ["partial", "f", ["list", 1, 0], "x", 3]), (["Sinc", "v00"], "piecewise([1, x = 0], [sin(x)/x, true])"), (["Zeta", 2, "v00"], ["hurwitz_zeta", 2, "x"]),
    (["LaguerreL", 2, 3, "v00"], ["laguerre_l", 2, "x", 3]), (["Beta", "v00", 2, 3], ["opaque", "Beta", "x", 2, 3]),
]
VERIN = [("zeta_function′(0)", ["opaque", "derivative_of", "zeta_function", 1, 0]), ("∂₂∂₁f(x, 3)", ["partial", "f", ["list", 1, 1], "x", 3]), ("polylog(x, 2)", ["polylog", 2, "x"]), ("gamma_upper(x, 3)", ["gamma_upper", 3, "x"]), ("zeta_function(2, x)", ["hurwitz_zeta", 2, "x"]),
         ("∂₂legendre(x, 3)", ["opaque", "partial_derivative", "legendre", ["list", 0, 1], "x", 3])]
SAMPLES = {  # arguments for tests/mathematica_conversion.py
    "airy_ai": [["1/3"]], "airy_bi": [["1/3"]], "airy_ai_prime": [["1/3"]], "airy_bi_prime": [["1/3"]], "legendre_p": [[3, "1/3"]], "hermite_h": [[3, "1/3"]], "laguerre_l": [[3, "1/3"], [3, "1/3", 2]],
    "chebyshev_t": [[3, "1/3"]], "chebyshev_u": [[3, "1/3"]], "beta": [["1/3", 2]], "hurwitz_zeta": [[3, "1/3"]], "harmonic": [[5], ["1/3"]], "rising_factorial": [["1/3", 3]], "falling_factorial": [["7/3", 3]],
    "arcoth": [[3]], "dirac_delta": [], "partial": [],
}
SAMPLES = {head: [[parse(x) if isinstance(x, str) else x for x in a] for a in rows] for head, rows in SAMPLES.items()}


def faults():
    found = []
    for q, *answers in ANSWERS:
        for kind, texts in zip(("right", "wrong"), answers):
            for a in texts:
                answer = {"kind": "value", "value": parse(a, q["functions"])} if isinstance(a, str) else a
                summary = report(q, {}, {"steps": [answer]})["summary"]
                if (summary == "right") != (kind == "right"):
                    found.append(f"{q['check']}: the {kind} answer {a} is judged: {summary}; {findings(q, {}, answer)['notes'] if answer['kind'] == 'value' else ''}")
    spec = importlib.util.spec_from_file_location("mathematica_calculus", ROOT / "systems/mathematica/areas/calculus_probability.py")
    area = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(area)
    reader = area._WithFunctions(Names(["x"], ["f"]))
    for form, want in KERNEL:
        got = reader.read(form)
        if got != (parse(want) if isinstance(want, str) else want):
            found.append(f"reads {form} as {show(got)}")
    for text, want in VERIN:
        if (got := parse(text, ("f",), "verin")) != want:
            found.append(f"reads {text} as {got}")
    return found

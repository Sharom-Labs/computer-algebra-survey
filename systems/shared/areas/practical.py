"""Practical features with SymPy's interface: digits, fast functions, generated code, plots, and interrupts.

Digits: N(x, n). Functions: lambdify with its own choice of modules, called with numbers and with arrays. Code: ccode, fcode, rust_code, jscode.
Plots: the data of plot(..., show=False) with its default options. Interrupts: Ctrl-C to a session of its own (session.py).
"""
import math
import sys

import session
import sympy as S
from area_files import NotOffered
from code_sandbox import run_code
from described import described

sys.set_int_max_str_digits(0)  # one answer has 65,050 digits
LIBRARY = ("pi", "E")


def text(x):
    """One number as text; a complex one as "re,im"."""
    try:
        if isinstance(x, complex) or hasattr(x, "imag") and not isinstance(x, (int, float)) and x.imag != 0:
            return f"{float(x.real)!r},{float(x.imag)!r}"
        return repr(float(x.real if hasattr(x, "real") else x))
    except (TypeError, ValueError, OverflowError) as error:
        return f"error: {type(error).__name__}: {error}"[:150]


def evaluate(system, step, results):
    out, r = [], None
    for n in step["digits"]:
        try:
            r = S.N(system.build(step["of"], results), n)
            if r.is_number and r.as_real_imag()[1].is_Float and abs(r.as_real_imag()[1]) < S.Float(10) ** -n:
                r = r.as_real_imag()[0]  # an imaginary part that is 0 as far as its digits say, such as 0.e-23*I
            out.append({"asked": n, "text": str(r)} if r.is_number and not r.atoms(S.Integral, S.Sum) else {"asked": n, "why": f"not a number: {r}"[:150]})
        except (ArithmeticError, ValueError, NotImplementedError, TypeError) as error:
            out.append({"asked": n, "why": f"{type(error).__name__}: {error}"[:150]})
    return r, {"kind": "digits", "results": out}


def list_permutations(system, step, results):
    from sympy.combinatorics.named_groups import SymmetricGroup
    found = [p for p in SymmetricGroup(step["of"]).generate(af=True) if p[0] == 0]
    return found, {"kind": "value", "value": len(found)}


def compile_function(system, step, results):
    """lambdify, as its documentation shows it for arrays."""
    import numpy as np
    names = [system.symbols[v] for v in step["variables"]]
    f = S.lambdify(names, system.build(step["of"], results))
    points = [[float(c) for c in p] for p in step["points"]]
    scalar = []
    for p in points:
        try:
            scalar.append(text(f(*p)))
        except (ArithmeticError, ValueError, TypeError, NameError) as error:
            scalar.append(f"error: {type(error).__name__}: {error}"[:150])
    out = {"kind": "numbers", "scalar": scalar, "array": None, "shape": None}
    try:
        g = np.asarray(f(*(np.array(c) for c in zip(*points))))
        out.update(shape=list(g.shape), array=[text(x) for x in g.ravel()])
        if len(out["array"]) != len(points):
            out["array"] = []
    except (ArithmeticError, ValueError, TypeError, NameError) as error:
        out["why"] = f"{type(error).__name__}: {error}"[:150]
    return f, out


def generate_code(system, step, results):
    """The code printers. A Piecewise needs a last case without a condition, so their message says; nan stands for "no value" there."""
    language = step["language"]
    system.options = {**system.options, "decimals": "float"}
    e = system.build(step["of"], results)
    if language == "C":
        e = e.doit()
    undefined = S.Symbol("NaN") if language in ("JavaScript", "Fortran") else S.nan
    e = e.replace(lambda x: isinstance(x, S.Piecewise) and x.args[-1][1] != S.true, lambda x: S.Piecewise(*x.args, (undefined, True)))
    prelude = ""
    if language == "C":
        code = S.ccode(e, standard="C99")
    elif language == "Fortran":
        constants, unsupported, code = S.fcode(e, standard=2008, source_format="free", human=False)
        if unsupported - {S.nan}:
            raise NotOffered(f"in Fortran: {', '.join(map(str, unsupported))}", "fcode itself lists it as not supported")
        prelude = "".join(f"  real(8), parameter :: {c} = {v}\n" for c, v in sorted(constants, key=str) if str(c) not in LIBRARY)
        if "NaN" in code:
            prelude += "  real(8), parameter :: NaN = transfer(int(z'7FF8000000000000', 8), 1d0)\n"
    elif language == "Rust":
        code = S.rust_code(e)
    elif language == "JavaScript":
        code = S.jscode(e)
    else:
        raise NotImplementedError(language)
    ran = run_code(language, code, step["variables"], step["points"], "expression", prelude)
    if not ran["compiled"] and language in ("Fortran", "Rust"):  # the other form in the documentation: an assignment, with if instead of merge
        name = "f" if language == "Fortran" else "result"
        other = S.fcode(e, assign_to=name, standard=2008, source_format="free", human=False)[2] if language == "Fortran" else S.rust_code(e, assign_to=name)
        again = run_code(language, other, step["variables"], step["points"], "statements", prelude)
        if again["compiled"]:
            code, ran = other, again
    return code, {"kind": "code", "language": language, "code": code, "ran": ran}


def plot(system, step, results):
    import matplotlib
    matplotlib.use("Agg")
    x, a, b = system.symbols[step["variable"]], system.build(step["from"], results), system.build(step["to"], results)
    of, more = system.build(step["of"], results), {"detect_poles": True} if getattr(system, "style", None) == "poles" else {}
    p = S.plot(of, (x, a, b), show=False, **more)
    call = f"plot({of.subs(x, S.Symbol('x'))}, (x, {a}, {b}){', detect_poles=True' if more else ''})"
    lines, line = [], []
    for u, v in zip(*p[0].get_data()[:2]):
        u, v = complex(u), complex(v) if v is not None else complex(math.nan)
        if math.isfinite(v.real) and abs(v.imag) < 1e-12:
            line.append([float(f"{u.real:.12g}"), float(f"{v.real:.12g}")])
        elif line:
            lines.append(line)
            line = []
    return p, {"kind": "plot", "lines": [*lines, *([line] if line else [])], "points": [], "call": call}


def prove(system, step, results):
    raise NotImplementedError("proofs for a proof checker")


def interrupt(system, step, results):
    return None, session.interrupt(system, step)


def shown(operation):
    def call(system, step, results):
        raw, answer = operation(system, step, results)
        return raw, described(answer)
    return call


OPERATIONS = {"list_permutations": list_permutations, "prove": prove, **{f.__name__: shown(f) for f in (evaluate, compile_function, generate_code, plot, interrupt)}}

"""Checks for derivations, one step after the other, and for physical quantities. What an answer looks like is said at each function."""
from fractions import Fraction

import mpmath as mp
from check import _findings, found, point_text
from evaluate import Undefined, Unknown, real, same, value
from expressions import parse, show, walk

# ---------------------------------------------------------------- derivations

def antiderivatives(e, env):
    """`e` with every indefinite integral replaced by a letter, and the values of these letters: the integral from a fixed point."""
    found_, env = {}, dict(env)

    def go(x):
        if not isinstance(x, list):
            return x
        if x[0] == "integral" and len(x) == 3:
            body, v = go(x[1]), x[2]
            name = f"antiderivative_{len(found_)}"
            inner = {**env, **found_}
            found_[name] = mp.quad(lambda t: value(body, {**inner, v: t}), mp.linspace(START.get(v, env[v] * 0 + 1), env[v], 5))
            return name
        return [x[0], *map(go, x[1:])]
    out = go(e)
    return out, {**env, **found_}


START = {}


def constant_apart(left, right, envs):
    """Are both sides equal up to a constant, at points that lie close together?"""
    gaps = []
    for env in envs:
        a, ea = antiderivatives(left, env)
        b, eb = antiderivatives(right, env)
        gaps.append(real(value(a, ea) - value(b, eb)))
    return all(same(g, gaps[0], mp.mpf(10) ** -9) for g in gaps)


def solutions_of(claim, unknown, env, known):
    """The known solutions, and what a search from many starts finds in addition; each has to satisfy the claim."""
    def holds(c, x):
        if c[0] in ("or", "and"):
            return (any if c[0] == "or" else all)(holds(p, x) for p in c[1:])
        if c[0] == "const":
            return c[1] == "true"
        try:
            l, r = value(c[1], {**env, unknown: x}), value(c[2], {**env, unknown: x})
            return same(l, r, mp.mpf(10) ** -9) if c[0] == "eq" else value(c, {**env, unknown: x})
        except Undefined:
            return False
    lost = [x for x in known if not holds(claim, x)]
    extra = []
    for part in [p for p in walk(claim) if isinstance(p, list) and p[0] == "eq"]:
        f = lambda x: value(["subtract", part[1], part[2]], {**env, unknown: x})
        for start in (-20.3, -4.7, -1.9, -0.6, 0.45, 1.2, 2.8, 7.1, 31.3):
            try:
                x = mp.findroot(f, start, tol=1e-25)
            except (ValueError, ZeroDivisionError, Undefined, Unknown):
                continue
            if holds(claim, x) and not any(same(x, k, mp.mpf(10) ** -8) for k in known):
                extra.append(x)
    return lost, extra


def _steps(problem, check, goal, answer, points):
    """answer: {"kind": "steps", "claims": [{"says": ["eq", left, right], "where": {"u": tree}} or {"says": equation, "solutions": "x"}], "answer": answer}

    An equality has to hold at every point, and with an indefinite integral, up to a constant. An equation has to keep the solutions: none lost, none new."""
    f = _findings({**problem, "problem": goal["task"], "check": check["answer"]}, {"steps": [goal["task"]]}, answer["answer"]) if answer.get("answer") else found("no", correct_why="no answer at the end")
    if f["correct"] != "yes":
        return f
    for k, c in enumerate(answer["claims"], 1):
        says, text = c["says"], f"step {k}: {show(c['says'])[:120]}"
        if "solutions" in c:
            env = points[0]
            lost, extra = solutions_of(says, c["solutions"], env, [real(value(parse(s), env)) for s in check["known"]])
            if lost or extra:
                return found("no", correct_why=f"{text} {'loses' if lost else 'adds'} the solution {c['solutions']} = {mp.nstr((lost or extra)[0], 8)}")
            continue
        if says[0] != "eq":
            raise Unknown(text)
        tried = 0
        for p in points[:4]:
            p = {**p, **{u: real(value(e, p)) for u, e in c.get("where", {}).items()}}
            try:
                inside = [x[2] for x in walk(says) if isinstance(x, list) and x[0] == "integral" and len(x) == 3]
                if inside:
                    where = c.get("where", {})
                    v = next((v for v in [*inside, *p] if v not in where and not callable(p[v])), inside[0])
                    near = [{**p, v: p[v] + d} for d in (0, mp.mpf("0.01"), mp.mpf("0.03"))]
                    near = [{**q, **{u: real(value(e, q)) for u, e in where.items()}} for q in near]
                    START.update(near[0])
                    good = constant_apart(says[1], says[2], near)
                else:
                    a, b = real(value(says[1], p)), real(value(says[2], p))
                    good = equal(a, b)
            except Undefined:
                continue
            tried += 1
            if not good:
                return found("no", correct_why=f"{text} is wrong at {point_text(p, [v for v in p if not callable(p[v])])}"[:290])
        if not tried:
            raise Unknown(f"no point to try {text}")
    least = check.get("least", 2)
    if len(answer["claims"]) < least:
        return found("yes", "some missing", complete_why=f"only {len(answer['claims'])} step{'s' * (len(answer['claims']) != 1)}; a derivation by hand has at least {least}")
    return found("yes", "every result")


def equal(a, b):
    if isinstance(a, mp.matrix) or isinstance(b, mp.matrix):
        return isinstance(a, mp.matrix) and isinstance(b, mp.matrix) and (a.rows, a.cols) == (b.rows, b.cols) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, list) or isinstance(b, list):
        return isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and all(map(equal, a, b))
    return same(a, b)


# ---------------------------------------------------------------- physical quantities

BASE = ("m", "kg", "s", "A", "K", "mol", "bit")
ELEMENTARY_CHARGE, BOLTZMANN = Fraction(1602176634, 10**28), Fraction(1380649, 10**29)  # exact since 2019


def _units():
    """name: (factor to the base units, exponents of BASE, offset)"""
    u = {"meter": (1, "m"), "kilogram": (1, "kg"), "second": (1, "s"), "ampere": (1, "A"), "kelvin": (1, "K"), "mole": (1, "mol"), "bit": (1, "bit"),
         "gram": (Fraction(1, 1000), "kg"), "minute": (60, "s"), "hour": (3600, "s"), "day": (86400, "s"), "foot": (Fraction(3048, 10000), "m"), "inch": (Fraction(254, 10000), "m"), "mile": (Fraction(1609344, 1000), "m"),
         "liter": (Fraction(1, 1000), "m^3"), "newton": (1, "kg m s^-2"), "joule": (1, "kg m^2 s^-2"), "watt": (1, "kg m^2 s^-3"), "pascal": (1, "kg m^-1 s^-2"), "bar": (100000, "kg m^-1 s^-2"),
         "volt": (1, "kg m^2 s^-3 A^-1"), "coulomb": (1, "A s"), "tesla": (1, "kg s^-2 A^-1"), "hertz": (1, "s^-1"), "byte": (8, "bit"), "electronvolt": (ELEMENTARY_CHARGE, "kg m^2 s^-2"), "radian": (1, ""), "one": (1, ""),
         "degree_celsius": (1, "K", Fraction(27315, 100)), "degree_fahrenheit": (Fraction(5, 9), "K", Fraction(45967, 180)),
         "degree_celsius_difference": (1, "K"), "degree_fahrenheit_difference": (Fraction(5, 9), "K"), "speed_of_light": (299792458, "m s^-1"), "elementary_charge": (ELEMENTARY_CHARGE, "A s"), "boltzmann_constant": (BOLTZMANN, "kg m^2 s^-2 K^-1")}
    out = {}
    for name, (factor, words, *offset) in u.items():
        d = dict.fromkeys(BASE, Fraction(0))
        for w in words.split():
            base, _, power = w.partition("^")
            d[base] = Fraction(power or 1)
        out[name] = (mp.mpf(Fraction(factor).numerator) / Fraction(factor).denominator, tuple(d[b] for b in BASE), offset[0] if offset else 0)
    for prefix, size in (("kilo", 3), ("mega", 6), ("giga", 9), ("centi", -2), ("milli", -3), ("micro", -6), ("nano", -9), ("pico", -12)):
        for name in ("meter", "second", "hertz", "byte", "gram", "pascal", "volt", "watt"):
            if prefix + name not in out:
                out[prefix + name] = (out[name][0] * mp.mpf(10) ** size, out[name][1], 0)
    return out


UNITS = _units()


class Mismatch(Exception):
    """A sum or comparison of things that don't fit together."""


def unit(e):
    """(factor, exponents) of a product of powers of units."""
    if isinstance(e, str):
        if e not in UNITS:
            raise Unknown(f"unit {e}")
        return UNITS[e][:2]
    if isinstance(e, int):
        return mp.mpf(e), (Fraction(0),) * len(BASE)
    h, *a = e
    if h == "power":
        f, d = unit(a[0])
        n = exact(a[1])
        return mp.power(f, mp.mpf(n.numerator) / n.denominator), tuple(x * n for x in d)
    if h in ("multiply", "divide"):
        f, d = unit(a[0])
        for x in a[1:]:
            g, c = unit(x)
            f, d = (f * g, tuple(map(sum, zip(d, c)))) if h == "multiply" else (f / g, tuple(x - y for x, y in zip(d, c)))
        return f, d
    raise Unknown(f"unit {show(e)}")


def exact(e):
    if isinstance(e, int):
        return Fraction(e)
    if e[0] == "decimal":
        return Fraction(e[1])
    if e[0] == "negate":
        return -exact(e[1])
    if e[0] == "divide":
        return exact(e[1]) / exact(e[2])
    raise Unknown(f"exponent {show(e)}")


NONE = (Fraction(0),) * len(BASE)


def measure(e, env):
    """(value in base units, exponents) of an expression with quantities."""
    if isinstance(e, list) and e[0] not in ("const", "decimal"):
        h, *a = e
        if h == "quantity":
            v = real(value(a[0], env))
            if isinstance(a[1], str) and a[1] in UNITS and UNITS[a[1]][2]:  # a point on a temperature scale, not a difference
                f, d, offset = UNITS[a[1]]
                return v * f + mp.mpf(offset.numerator) / offset.denominator, d
            f, d = unit(a[1])
            return v * f, d
        parts = [measure(x, env) for x in a] if h in ("add", "subtract", "negate", "multiply", "divide", "sqrt", "power", "eq", "lt", "gt") else []
        if h in ("add", "subtract", "eq", "lt", "gt"):
            if len({d for _, d in parts}) > 1:
                raise Mismatch(f"{show(e)[:80]}")
            v = [x for x, _ in parts]
            return {"add": lambda: mp.fsum(v), "subtract": lambda: v[0] - v[1], "eq": lambda: same(v[0], v[1]), "lt": lambda: v[0] < v[1], "gt": lambda: v[0] > v[1]}[h](), parts[0][1]
        if h == "negate":
            return -parts[0][0], parts[0][1]
        if h == "multiply":
            return mp.fprod(v for v, _ in parts), tuple(map(sum, zip(*(d for _, d in parts))))
        if h == "divide":
            return parts[0][0] / parts[1][0], tuple(x - y for x, y in zip(parts[0][1], parts[1][1]))
        if h in ("sqrt", "power"):
            n = Fraction(1, 2) if h == "sqrt" else exact(a[1])
            return mp.power(parts[0][0], mp.mpf(n.numerator) / n.denominator), tuple(x * n for x in parts[0][1])
        for x in a:
            if isinstance(x, list) and measure(x, env)[1] != NONE:
                raise Mismatch(f"{h} of something with a unit")
        return real(value([h, *(["decimal", mp.nstr(measure(x, env)[0], 35)] for x in a)], {})), NONE
    return real(value(e, env)), NONE


def _quantity(problem, check, goal, answer, points):
    """answer: {"kind": "quantity", "value": tree, "unit": tree}, {"kind": "refused", "why": "..."}, or {"kind": "left", "text": "..."} for a sum that is left standing"""
    try:
        want, dimension = measure(goal["of"], points[0] if points else {})
        fits = "in" not in goal or unit(goal["in"])[1] == dimension
    except Mismatch:
        fits = False
    if not fits:
        if answer["kind"] == "refused":
            return found("yes", "every result")
        if answer["kind"] == "left":
            return found("yes", "some missing", complete_why=f"doesn't refuse; it leaves {answer['text'][:80]}")
        return found("no", correct_why=f"gives {show(answer['value'])[:40]} {show(answer['unit'])[:40]}, but these units don't fit together")
    if answer["kind"] == "refused":
        return found("no", correct_why=f"refuses units that fit together: {answer['why'][:120]}")
    if answer["kind"] == "left":
        return found("yes", "some missing", complete_why=f"not finished: {answer['text'][:100]}")
    got, d = measure(["quantity", answer["value"], answer["unit"]], points[0] if points else {})
    if d != dimension:
        return found("no", correct_why=f"{show(answer['unit'])[:60]} is another kind of quantity")
    if not same(got / want if want else got, 1 if want else 0, mp.mpf(check.get("tolerance", "1e-9"))):
        return found("no", correct_why=f"{show(answer['value'])[:40]} {show(answer['unit'])[:60]} is {mp.nstr(got / want if want else got, 8)} times the right value")
    if "in" in goal and not check.get("any_unit"):
        f = unit(goal["in"])[0]
        offset = UNITS.get(answer["unit"], (0, 0, 0))[2] if isinstance(answer["unit"], str) else 0
        if not offset and not same(unit(answer["unit"])[0] / f, 1):
            return found("yes", "some missing", complete_why=f"right, but in {show(answer['unit'])[:60]}, not in {show(goal['in'])[:60]}")
    return found("yes", "every result")


def _only_with_units(*a):
    raise Unknown("a quantity with a unit")


METHODS = {"steps": _steps, "quantity": _quantity}
HEADS = {"quantity": (2, 2, _only_with_units)}

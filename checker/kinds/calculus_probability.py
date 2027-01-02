"""Checks and functions for calculus and probability: orthogonal polynomials, Airy and related functions, derivatives of unknown
functions, and differential equations that are the same up to a factor."""
import random

import mpmath as mp

from check import compare, conditional, found, point_text, samples, tree
from evaluate import Undefined, symbols, value
from expressions import HEADS as KNOWN
from expressions import parse

# ---------------------------------------------------------------- functions


def _partial(f, orders, *places):
    """partial(f, [2, 0], x, y): the second derivative of f by its first argument, at (x, y)."""
    orders = tuple(int(n) for n in orders)
    if len(orders) != len(places):
        raise Undefined("one order for each argument")
    if len(places) == 1:
        return mp.diff(f, places[0], orders[0])
    return mp.diff(f, places, orders)


def _laguerre(n, x, a=0):
    return mp.laguerre(n, a, x)


def _delta(x):
    """Zero away from 0: a missing or added delta can only be seen by an integral, so no problem here depends on it."""
    if x == 0:
        raise Undefined("delta at 0")
    return mp.mpf(0)


def _q_digamma(z, q):
    """The logarithmic derivative by z of the q-gamma function, for 0 < q < 1."""
    if isinstance(q, mp.mpc) or not 0 < q < 1:
        raise Undefined("q_digamma outside 0 < q < 1")
    return -mp.log(1 - q) + mp.log(q) * mp.nsum(lambda n: q ** (n + z) / (1 - q ** (n + z)), [0, mp.inf])


HEADS = {
    "partial": (3, None, _partial),
    "airy_ai": (1, 1, mp.airyai), "airy_bi": (1, 1, mp.airybi),
    "legendre_p": (2, 2, mp.legendre), "hermite_h": (2, 2, mp.hermite),
    "laguerre_l": (2, 3, _laguerre),  # laguerre_l(n, x), or laguerre_l(n, x, a) for the associated ones
    "chebyshev_t": (2, 2, mp.chebyt), "chebyshev_u": (2, 2, mp.chebyu),
    "beta": (2, 2, mp.beta), "hurwitz_zeta": (2, 2, mp.zeta), "harmonic": (1, 1, mp.harmonic),
    "dirac_delta": (1, 1, _delta),
    # only in answers of systems
    "q_digamma": (2, 2, _q_digamma),
    "airy_ai_prime": (1, 1, lambda x: mp.airyai(x, derivative=1)), "airy_bi_prime": (1, 1, lambda x: mp.airybi(x, derivative=1)),
    "rising_factorial": (2, 2, mp.rf), "falling_factorial": (2, 2, mp.ff), "arcoth": (1, 1, mp.acoth),
}

HEADS = {name: entry for name, entry in HEADS.items() if name not in KNOWN}  # another file may have them, with the same meaning

# ---------------------------------------------------------------- tiny and huge values


def _same_digits(problem, check, goal, answer, points):
    """Equal to 12 digits of the value itself, however small it is: 0 is not good enough for 1e-44."""
    for p in points or [{}]:
        mine, right = value(answer["value"], p), value(tree(check["value"]), p)
        if abs(mine - right) > abs(right) * mp.mpf(10) ** -12:
            return found("no", correct_why=f"{mp.nstr(mine, 8)}, but {mp.nstr(right, 8)} is right")
    return found("yes")


# ---------------------------------------------------------------- expansions


def _expansion(problem, check, goal, answer, points):
    """The first terms of an asymptotic expansion. `last` is the last term that is asked for: the answer may differ from the known one
    only by less than that, so further right terms do no harm, and a missing one is noticed. `places`: where to look."""
    known, last, x = tree(check["value"]), tree(check["last"]), goal.get("result") or goal["variable"]
    small = goal["at"] == 0
    places = [mp.mpf(t) for t in check.get("places", ["1e-8", "1e-16"] if small else ["1e8", "1e16"])]
    for p in points[:4] or [{}]:
        gaps = []
        with mp.workdps(120):
            for t in places:
                near = [t] if small else [t, t + 1]  # a cosine may be nearly 0 at one of them, and hide a wrong factor
                gaps.append(max(abs(value(answer["value"], env) - value(known, env)) / abs(value(last, env)) for env in ({**p, x: y} for y in near)))
        if not (gaps[1] < 1e-3 and gaps[1] <= gaps[0] + mp.mpf(10) ** -60):
            return found("no", correct_why=f"at {x} = {mp.nstr(places[1], 3)} it differs by {mp.nstr(gaps[1], 4)} times the last term")
    return found("yes")


# ---------------------------------------------------------------- unknown functions


def _smooth(rng, count):
    """A positive, smooth function of `count` variables with no symmetry that could hide a mistake."""
    w = [mp.mpf(rng.uniform(0.3, 0.9)) for _ in range(count)]
    v = [mp.mpf(rng.uniform(-0.5, 0.5)) for _ in range(count)]
    c, d = mp.mpf(rng.uniform(0.2, 0.6)), mp.mpf(rng.uniform(0, 1))
    return lambda *x: 2 + c * mp.sin(d + mp.fsum(a * t for a, t in zip(w, x))) + mp.exp(mp.fsum(a * t for a, t in zip(v, x))) / 3


def _arguments(e, out):
    """How many arguments each unknown function takes."""
    if isinstance(e, list):
        if e[0] == "call":
            out[e[1]] = len(e) - 2
        elif e[0] == "partial" and isinstance(e[1], str):
            out[e[1]] = len(e) - 3
        for x in e[1:]:
            _arguments(x, out)
    return out


def _known(problem, check):
    return parse(check["value"], problem["functions"])


def _equals_functions(problem, check, goal, answer, points):
    """Equal when concrete functions are put in for the unknown ones: three choices, at four points each."""
    known, v, rng, pairs = _known(problem, check), answer["value"], random.Random(5), []
    count = {**_arguments(v, {}), **_arguments(known, {})}
    names = (symbols(v) | symbols(known)) - set(problem["functions"])
    for choice in range(3):
        functions = {f: _smooth(rng, n) for f, n in sorted(count.items())}
        for p in points[4 * choice:4 * choice + 4] or points[:1]:
            env = {**p, **functions}
            pairs.append((point_text(p, names), lambda env=env: value(v, env), lambda env=env: value(known, env)))
    return compare(pairs, [], mp.mpf(check.get("tolerance", 1e-12)), conditional(v))


def _equations(e):
    parts = e[1:] if e[0] in ("list", "and") else [e]
    return [["subtract", p[1], p[2]] if p[0] == "eq" else p for p in parts]


def _same_equations(problem, check, goal, answer, points):
    """Differential equations for unknown functions that say the same, whatever factor they are multiplied by, and in any order.

    At a point, all derivatives below `check["order"]` are left as some smooth functions have them; then the equations are linear in
    the highest ones. Both systems have to give the same highest derivatives, and the answer has to determine them."""
    known, got = _equations(_known(problem, check)), _equations(answer["value"])
    if len(known) != len(got):
        return found("no", correct_why=f"{len(got)} equations, but {len(known)} are needed")
    order, names = check["order"], sorted(problem["functions"])
    count, rng = _arguments(["list", *known], {}), random.Random(7)
    variables = goal["variables"][1:] if isinstance(goal.get("variables"), list) else [goal["variable"]]
    for p in points[:5]:
        base, at = {f: _smooth(rng, count[f]) for f in names}, [p[x] for x in variables]

        def residuals(equations, c):
            env = {**p}
            for k, f in enumerate(names):
                env[f] = lambda *x, g=base[f], a=c[k]: g(*x) + a * (x[0] - at[0]) ** order / mp.factorial(order)
            return [value(q, env) for q in equations]

        def linear(equations):
            n = len(names)
            zero = residuals(equations, [mp.mpf(0)] * n)
            columns = [residuals(equations, [mp.mpf(j == k) for j in range(n)]) for k in range(n)]
            return mp.matrix([[columns[k][r] - zero[r] for k in range(n)] for r in range(n)]), mp.matrix(zero)
        (a, r), (b, s) = linear(known), linear(got)
        highest = mp.lu_solve(a, -r)
        left = b * highest + s
        scale = mp.mnorm(b) + mp.norm(s)
        if abs(mp.det(b)) < mp.mpf(10) ** -15 or mp.norm(left) > mp.mpf(10) ** -12 * (1 + scale):
            return found("no", correct_why=f"at {point_text(p, variables)}: another equation")
    return found("yes")


METHODS = {"same_digits": _same_digits, "expansion": _expansion, "equals_functions": _equals_functions, "same_equations": _same_equations}

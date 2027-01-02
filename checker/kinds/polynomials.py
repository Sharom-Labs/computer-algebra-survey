"""Checks of polynomials and rational functions.

factored           the product is right, and its factors are the irreducible `factors` [[text, multiplicity], ...] up to constants
proportional       `value` times a constant other than 0
partial_fractions  the same function, as a sum of at least `terms` parts
ideal              a lexicographic Gröbner basis of the same ideal as `value`
"""
import itertools
import random
from fractions import Fraction

import mpmath as mp
from check import compare, conditional, found, point_text, tree
from evaluate import Unknown, same, symbols, value
from expressions import show


def polynomial(e, names, modulus=None):
    """{exponents: coefficient} with exact coefficients."""
    clean = lambda d: {k: c for k, c in ((k, c % modulus if modulus else c) for k, c in d.items()) if c}

    def times(a, b):
        out = {}
        for (k, c), (l, d) in itertools.product(a.items(), b.items()):
            m = tuple(map(sum, zip(k, l)))
            out[m] = out.get(m, 0) + c * d
        return clean(out)

    def add(a, b, sign=1):
        out = dict(a)
        for k, c in b.items():
            out[k] = out.get(k, 0) + sign * c
        return clean(out)
    one = (0,) * len(names)

    def go(e):
        if isinstance(e, int):
            return clean({one: Fraction(e) if not modulus else e})
        if isinstance(e, str):
            if e not in names:
                raise Unknown(f"symbol {e}")
            return {tuple(int(x == e) for x in names): Fraction(1) if not modulus else 1}
        head, *a = e
        if head == "add":
            r = {}
            for x in a:
                r = add(r, go(x))
            return r
        if head == "subtract":
            return add(go(a[0]), go(a[1]), -1)
        if head == "negate":
            return add({}, go(a[0]), -1)
        if head == "multiply":
            r = go(1)
            for x in a:
                r = times(r, go(x))
            return r
        if head == "power" and isinstance(a[1], int) and 0 <= a[1] < 200:
            r, b = go(1), go(a[0])
            for _ in range(a[1]):
                r = times(r, b)
            return r
        if head == "divide":
            d = go(a[1])
            if set(d) == {one}:
                c = d[one]
                return times(go(a[0]), {one: pow(c, -1, modulus) if modulus else 1 / c})
        raise Unknown(f"not a polynomial: {show(e)[:80]}")
    return go(e)


def sides(e):
    return ["subtract", e[1], e[2]] if isinstance(e, list) and e[0] == "eq" else e


def factors_of(e, k=1):
    if isinstance(e, list):
        if e[0] == "multiply":
            return [x for y in e[1:] for x in factors_of(y, k)]
        if e[0] == "negate":
            return [(-1, 1), *factors_of(e[1], k)]
        if e[0] == "divide":
            return factors_of(e[1], k) + factors_of(e[2], -k)
        if e[0] == "power" and isinstance(e[2], int):
            return factors_of(e[1], k * e[2])
    return [(e, k)]


def _factored(problem, check, goal, answer, points):
    """The product is right, and the factors are the irreducible `factors` [[text, multiplicity], ...] up to constants."""
    names, m = sorted(problem["symbols"]), goal.get("modulus")
    parts = factors_of(answer["value"])
    if m:
        lead = lambda d: d[max(d)]
        monic = lambda e: (lambda d: tuple(sorted((k, c * pow(lead(d), -1, m) % m) for k, c in d.items())))(polynomial(e, names, m))
        if polynomial(answer["value"], names, m) != polynomial(goal["of"], names, m):
            return found("no", correct_why=f"the product is another polynomial modulo {m}")
        known = {}
        for text, k in check["factors"]:
            known[monic(tree(text))] = k
        for e, k in parts:
            if symbols(e):
                if monic(e) not in known:
                    return found("yes", "some missing", complete_why=f"{show(e)[:100]} can be factored further")
                known[monic(e)] -= k
        return found("yes", "every result" if not any(known.values()) else "not known", "none needed")
    rng = random.Random(11)
    at = [{u: mp.mpc(rng.uniform(-2, 2), rng.uniform(-2, 2)) for u in names} for _ in range(6)]
    for p in at:
        if not same(value(answer["value"], p), value(goal["of"], p), 1e-18):
            return found("no", correct_why="the product is another expression")
    left = {text: k for text, k in check["factors"]}
    for e, k in parts:
        if not symbols(e):
            continue
        hit = next((t for t in left if same((r := [value(e, p) / value(tree(t), p) for p in at])[0], r[1], 1e-18) and all(same(r[0], x, 1e-18) for x in r)), None)
        if hit is None:
            return found("yes", "some missing", complete_why=f"{show(e)[:100]} isn't one of the irreducible factors")
        left[hit] -= k
    return found("yes", "every result" if not any(left.values()) else "some missing", "none needed", complete_why=f"missing: {[t for t, k in left.items() if k]}" if any(left.values()) else "")


def _proportional(problem, check, goal, answer, points):
    """A polynomial, or an equation, that is `value` times a constant other than 0."""
    want, got = sides(tree(check["value"])), sides(answer["value"])
    names = sorted(symbols(want) | symbols(got))
    extra = symbols(got) - symbols(want)
    if extra:
        return found("no", correct_why=f"still contains {', '.join(sorted(extra))}")
    rng = random.Random(13)
    at = [{u: mp.mpc(rng.uniform(-2, 2), rng.uniform(-2, 2)) for u in names} for _ in range(8)]
    ratios = [value(got, p) / value(want, p) for p in at]
    if abs(ratios[0]) < 1e-25 or not all(same(ratios[0], r, 1e-18) for r in ratios):
        return found("no", correct_why=f"not a multiple of {show(want)[:160]}")
    return found("yes", "every result", "none needed")


def _partial_fractions(problem, check, goal, answer, points):
    """The same function, written as a sum of at least `terms` parts."""
    def count(e):
        return sum(map(count, e[1:])) if isinstance(e, list) and e[0] in ("add", "subtract") else count(e[1]) if isinstance(e, list) and e[0] == "negate" else 1
    v = answer["value"]
    r = compare([(point_text(p, p), lambda p=p: value(v, p), lambda p=p: value(goal["of"], p)) for p in points], [], mp.mpf(10) ** -12, conditional(v))
    if r["correct"] == "yes" and count(v) < check["terms"]:
        return found("yes", "some missing", complete_why=f"{count(v)} parts, not {check['terms']}")
    return r


def _expanded(problem, check, goal, answer, points):
    """The same value, and no sum is left that is multiplied with something or raised to a power such as 2. A number in front of everything,
    a sum in a denominator, and a sum with a symbol as its exponent may stay."""
    v = answer["value"]
    r = compare([(point_text(p, p), lambda p=p: value(v, p), lambda p=p: value(goal["of"], p)) for p in points], [], mp.mpf(10) ** -12, conditional(v))

    def left(e):
        if isinstance(e, list) and e[0] in ("add", "subtract", "negate"):
            return next(filter(None, map(left, e[1:])), None)
        if isinstance(e, list) and e[0] == "divide" and not symbols(e[2]):
            return left(e[1])
        factors = [(x, k) for x, k in factors_of(e) if symbols(x) and k > 0]
        if len(factors) == 1 and factors[0][1] == 1 and factors[0][0] != e:
            return left(factors[0][0])
        return next((show(x) for x, k in factors if isinstance(x, list) and x[0] in ("add", "subtract") and (k > 1 or len(factors) > 1)), None)
    if r["correct"] == "yes" and (rest := left(v)):
        return found("yes", "some missing", complete_why=f"{rest[:100]} isn't multiplied out")
    return r


def _continued_fraction(problem, check, goal, answer, points):
    """a0 + 1/(a1 + 1/(a2 + ...)) is the function again, and every part is a polynomial. There is more than one such fraction."""
    v, x = answer["value"], goal["variable"]
    if not isinstance(v, list) or v[0] != "list" or len(v) < 3:
        return found("no", correct_why="not a list of at least two parts")
    try:
        for part in v[1:]:
            polynomial(part, [x])
    except Unknown:
        return found("no", correct_why="a part is no polynomial")
    whole = v[-1]
    for part in v[-2:0:-1]:
        whole = ["add", part, ["divide", 1, whole]]
    return compare([(point_text(p, p), lambda p=p: value(whole, p), lambda p=p: value(goal["of"], p)) for p in points], [], mp.mpf(10) ** -12, True)


def _ideal(problem, check, goal, answer, points):
    """A lexicographic Gröbner basis of the same ideal: both sets reduce each other to 0, and so do all S-polynomials of the answer."""
    names = goal["unknowns"][1:]
    f = [polynomial(sides(e), names) for e in answer["value"][1:]]
    g = [polynomial(tree(t), names) for t in check["value"]]
    f, over = [x for x in f if x], lambda a, b: all(x >= y for x, y in zip(a, b))

    def scaled(h, c, shift):
        return {tuple(map(sum, zip(k, shift))): c * x for k, x in h.items()}

    def minus(a, b):
        out = dict(a)
        for k, c in b.items():
            out[k] = out.get(k, 0) - c
        return {k: c for k, c in out.items() if c}

    def rest(h, basis):
        h = dict(h)
        while h:
            top = max(h)
            d = next((d for d in basis if over(top, max(d))), None)
            if d is None:
                return h
            lead = max(d)
            h = minus(h, scaled(d, h[top] / d[lead], tuple(x - y for x, y in zip(top, lead))))
        return h
    for h in f:
        if rest(h, g):
            return found("no", correct_why="an element isn't in the ideal")
    for a, b in itertools.combinations(f, 2):
        la, lb = max(a), max(b)
        top = tuple(map(max, zip(la, lb)))
        s = minus(scaled(a, 1 / a[la], tuple(x - y for x, y in zip(top, la))), scaled(b, 1 / b[lb], tuple(x - y for x, y in zip(top, lb))))
        if rest(s, f):
            return found("no", correct_why="not a Gröbner basis for this order")
    for h in g:
        if rest(h, f):
            return found("yes", "some missing", complete_why="generates a smaller ideal")
    return found("yes", "every result", "none needed")


METHODS = {"factored": _factored, "proportional": _proportional, "partial_fractions": _partial_fractions, "continued_fraction": _continued_fraction, "expanded": _expanded, "ideal": _ideal}

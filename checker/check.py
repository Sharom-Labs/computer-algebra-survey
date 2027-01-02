"""Judges an answer by mathematics, with numbers from evaluate.py (40 digits), never by comparing text.

`findings` says separately whether an answer is correct, whether it is complete, and how it treats its conditions.
"Correct" is strong numeric evidence at many points, not a proof; "not correct" comes with a point that shows it.
"""
import itertools
import random
import signal

import mpmath as mp

from evaluate import Undefined, Unknown, binder, real, same, symbols, terms, value
from exact import exact
from expressions import parse, show, walk

UNEVALUATED = {"limit", "derivative", "integral", "sum", "product"}
HARMLESS = ("guard", "root")
EXCLUDED = ("outside the condition", "no branch")


BASIC = ("computed", "equals", "antiderivative", "solutions", "region", "ode", "inverse", "eigenvalues", "truth", "no_limit", "no_closed_form")
SAME_VALUE = ("simplify", "expand", "factor", "trigsimp", "compute")  # the answer is another form of `of`
METHODS = {}  # further kinds of checks, see extend.py


class Excluded(Undefined):
    """The answer's own conditions leave this point out."""


def tree(x, functions=()):
    return parse(x, functions) if isinstance(x, str) else x


def found(correct="not applicable", complete="not applicable", conditions="not applicable", **notes):
    return {"correct": correct, "complete": complete, "conditions": conditions, "notes": {k: v[:300] for k, v in notes.items() if v}}


def samples(problem, declared, wanted=12, ranges=None, seed=1):
    """Points for the declared symbols that satisfy the assumptions."""
    rng, out, tries = random.Random(seed), [], 0
    while len(out) < wanted and tries < 20000:
        tries += 1
        env = {}
        for name, d in declared.items():
            kind, sign = d.get("domain", "complex"), d.get("sign")
            if ranges and name in ranges:
                x = mp.mpf(rng.uniform(*ranges[name]))
            elif kind in ("integer", "natural"):
                x = mp.mpf(rng.randint(1 if sign == "positive" else 0 if kind == "natural" else -5, 6))
            else:
                x = mp.mpf(rng.uniform(0.1, 3) if sign in ("positive", "nonnegative") else -rng.uniform(0.1, 3) if sign == "negative" else rng.uniform(-3, 3))
                if kind == "complex" and len(out) % 2:
                    x = mp.mpc(x, rng.uniform(-3, 3))
            env[name] = x
        try:
            if all(value(a, env) for a in [*problem.get("assume", []), *problem.get("check", {}).get("where", [])]):
                out.append(env)
        except Undefined:
            pass
    return out


def degenerate(env, declared):
    """Integers that are 0 or equal apart from the sign, such as n = m in an orthogonality integral: special values, even if nobody listed them."""
    whole = [abs(env[k]) for k, d in declared.items() if d.get("domain") in ("integer", "natural") and k in env]
    return 0 in whole or len(set(whole)) < len(whole)


def special_points(check, base):
    for s in check.get("special", []):
        if base:
            yield {**base[1 % len(base)], **{k: value(tree(v), {}) for k, v in s.items() if k != "known"}}, s.get("known")


def point_text(env, names):
    return ", ".join(f"{k} = {mp.nstr(env[k], 6)}" for k in sorted(names) if k in env)


def conditional(e):
    """Does the answer state conditions itself?"""
    return any(isinstance(x, list) and (x[0] == "piecewise" and len(x) > 2 or x[:2] == ["opaque", "guard"]) for x in walk(e))


def answered(f):
    """The answer's own number. Its conditions may leave the point out; that isn't the same as having no value."""
    try:
        return f()
    except Undefined as error:
        if any(t in str(error) for t in EXCLUDED):
            raise Excluded(str(error)) from None
        raise


def compare(pairs, special, tolerance, states_conditions):
    """pairs: (point text, the answer's number, the right number) -> findings."""
    good = skipped = 0
    left_out, note, dropped = "", "", ""
    for text, got, want in pairs:
        try:
            right = want()
        except Undefined as error:
            skipped, note = skipped + 1, f"no right value at {text}: {error}"
            continue
        try:
            mine = answered(got)
        except Excluded:
            left_out = left_out or f"leaves out {text or 'the whole problem'}, where the value is {mp.nstr(right, 8)}"
            continue
        except Undefined as error:
            skipped, note = skipped + 1, f"the answer has no value at {text}: {error}"
            continue
        if same(mine, right, tolerance):
            good += 1
        elif same(mine, right, max(tolerance * 1000, 1e-7)):
            skipped, note = skipped + 1, f"nearly equal at {text}"
        else:
            return found("no", conditions="stated but wrong" if states_conditions else "none stated", correct_why=f"at {text or 'the number itself'}: {mp.nstr(mine, 8)}, but {mp.nstr(right, 8)} is right")
    for text, got, want in special:
        try:
            right = want()
        except Undefined:
            continue
        try:
            mine = answered(got)
        except Excluded:
            continue
        except Undefined:
            dropped = dropped or f"no value at {text}, where {mp.nstr(right, 8)} is right, and the answer doesn't say so"
            continue
        if not same(mine, right, max(tolerance, 1e-9)):
            dropped = dropped or f"at {text}: {mp.nstr(mine, 8)}, but {mp.nstr(right, 8)} is right"
    conditions = "dropped" if dropped else "needlessly narrow" if left_out else "all stated" if states_conditions else "none needed"
    return found("yes" if good else "undecided", conditions=conditions, correct_why="" if good else note or left_out or "no point to compare", conditions_why=dropped or left_out)


def reached(e, points):
    """Without the branches of piecewise answers that no point takes, so that only answers that matter count."""
    if not isinstance(e, list) or e[0] in ("const", "decimal", "ref"):
        return e
    if e[0] == "piecewise":
        taken = []
        for p in points:
            for k, pair in enumerate(e[1:]):
                try:
                    if value(pair[2], p):
                        taken.append(k)
                        break
                except (Undefined, Unknown):
                    return e
        if taken:
            keep = [pair for k, pair in enumerate(e[1:]) if k in taken]
            return reached(keep[0][1], points) if len(keep) == 1 and len(taken) == len(points) else ["piecewise", *([*pair[:1], reached(pair[1], points), pair[2]] for pair in keep)]
    return [e[0], *(reached(x, points) for x in e[1:])]


def unevaluated(e):
    """The parts that the system left undone or that we can't read. A root of a polynomial is a number, and its polynomial is part of it."""
    polynomials = [x[2] for x in walk(e) if isinstance(x, list) and x[:2] == ["opaque", "root"]]
    return [x for x in walk(e) if isinstance(x, list) and (x[0] in UNEVALUATED or x[0] == "opaque" and x[1] not in HARMLESS) and x not in polynomials]


# ---------------------------------------------------------------- right values from the problem itself

def put(e, old, new):
    if e == old:
        return new
    return [e[0], *(put(x, old, new) for x in e[1:])] if isinstance(e, list) and e[0] not in ("const", "decimal") else e


def integral(f, low, high):
    """Quadrature with two different subdivisions; unless they agree, there is no right value here (it may diverge)."""
    if mp.isinf(low) and mp.isinf(high):
        cuts = [[-mp.inf, -5, -1, 0, 1, 5, mp.inf], [-mp.inf, -7, -2, mp.mpf("0.3"), 3, 11, mp.inf]]
    elif mp.isinf(high) or mp.isinf(low):
        end, sign = (low, 1) if mp.isinf(high) else (high, -1)
        cuts = [[end + sign * c for c in (0, 1, 3, 10, 40)] + [sign * mp.inf], [end + sign * c for c in (0, mp.mpf("0.5"), 2, 7, 23, 90)] + [sign * mp.inf]]
        cuts = cuts if sign > 0 else [c[::-1] for c in cuts]
    else:
        cuts = [mp.linspace(low, high, n) for n in (5, 12)]
    with mp.workdps(30):
        try:
            (a, ea), (b, eb) = (mp.quad(f, c, error=True) for c in cuts)
        except (ZeroDivisionError, OverflowError) as error:
            raise Undefined(str(error)) from None
    if max(ea, eb) > 1e-12 * (1 + abs(a)) or not same(a, b, 1e-13):
        raise Undefined("the quadrature doesn't settle")
    return a


def limit(f, to, side):
    """The value that f settles to; infinity if it keeps growing; otherwise undefined."""
    def one(sign):
        with mp.workdps(120):
            if mp.isinf(to):
                xs = [sign * mp.mpf(10) ** k for k in (3, 6, 12, 24)]
            else:
                xs = [to + sign * mp.mpf(10) ** -k for k in (6, 12, 20, 30)]
            ys = [f(x) for x in xs]
        gaps = [abs(ys[k + 1] - ys[k]) for k in range(3)]
        if gaps[2] <= 1e-9 * (1 + abs(ys[3])) and gaps[2] <= gaps[0] + mp.mpf(10) ** -30:
            return ys[3]
        if all(abs(ys[k + 1]) > 10 * abs(ys[k]) for k in range(3)) and abs(ys[3]) > 1e5 and not isinstance(ys[3], mp.mpc):
            return mp.inf if ys[3] > 0 else -mp.inf
        raise Undefined("the values don't settle")
    if mp.isinf(to):
        return one(1 if to > 0 else -1)
    sides = {"left": [-1], "right": [1]}.get(side, [-1, 1])
    values = [one(s) for s in sides]
    if len(values) == 2 and not same(values[0], values[1], 1e-7):
        raise Undefined("the two sides differ")
    return values[-1]


def truth(goal, env):
    """The right value of the problem at a point, from its definition."""
    op, x = goal["operation"], goal.get("variable")
    f = lambda t: value(goal["of"], {**env, x: t})
    if op == "integrate":
        return real(integral(f, real(value(goal["from"], env)), real(value(goal["to"], env))))
    if op == "sum":
        low, high = real(value(goal["from"], env)), real(value(goal["to"], env))
        if isinstance(low, mp.mpc) or isinstance(high, mp.mpc):
            raise Undefined("a limit of the sum isn't real")
        if not mp.isinf(high) and (high < low or high - low > 2000):
            raise Undefined("empty or long sum")
        if mp.isinf(high):
            with mp.workdps(30):
                settled = mp.nsum(lambda k: f(mp.mpf(int(k))), [int(low), mp.inf], error=True)
            # with one of its methods, nsum returns the sum alone although the error was asked for
            total, error = settled if isinstance(settled, tuple) else (settled, None)
            if error is None:
                with mp.workdps(45):
                    again = mp.nsum(lambda k: f(mp.mpf(int(k))), [int(low), mp.inf])
                error = abs(again - total)
            if error > 1e-12 * (1 + abs(total)):
                raise Undefined("the sum doesn't settle")
            return total
        return binder("sum", [goal["of"], x, goal["from"], goal["to"]], env)
    if op == "limit":
        return limit(f, real(value(goal["to"], env)), goal.get("side", "both"))
    if op == "differentiate":
        return mp.diff(f, env[x], goal.get("order", 1))
    if op == "substitute":
        e = goal["of"]
        for old, new in goal["replace"]:
            e = put(e, old, new)
        return value(e, env)
    if op == "series":
        at = value(goal["at"], env)
        try:
            c = mp.taylor(f, at, goal["order"] - 1)
        except (ZeroDivisionError, ValueError) as error:
            raise Undefined(str(error)) from None
        if max(map(abs, c)) > mp.mpf(10) ** 20:
            raise Undefined("no Taylor series there")
        return mp.fsum(a * (env[x] - at) ** k for k, a in enumerate(c))
    if op == "determinant":
        return real(mp.det(value(goal["of"], env)))
    return value(goal["of"], env)  # another form of the same value


def exactly(v, known, goal):
    """Numbers without letters, such as a whole number of 20 digits: every digit counts. None if one of them isn't such a number."""
    if known is None:
        known = ["sum", goal["of"], goal["variable"], goal["from"], goal["to"]] if goal["operation"] == "sum" else goal["of"] if goal["operation"] in SAME_VALUE else None
    try:
        mine, right = exact(v), exact(known) if known is not None else None
    except Unknown:
        return None
    if right is None or isinstance(mine, list) != isinstance(right, list):
        return None
    return found("yes", conditions="none needed") if mine == right else found("no", conditions="none stated", correct_why=f"{str(mine)[:120]}, but {str(right)[:120]} is right")


# ---------------------------------------------------------------- judging by kind of problem

def findings(problem, way, answer):
    """correct, complete, and conditions of an answer that has a value, a truth value, values, or solutions.

    An answer only counts as wrong if it is also wrong when calculated with three times as many digits: differences of large
    numbers can lose more digits than we start with. The checker may take as long for an answer as a system may take for it."""
    def stop(*_):
        raise TimeoutError("more than 60 s of processor time")
    before = signal.signal(signal.SIGVTALRM, stop)
    signal.setitimer(signal.ITIMER_VIRTUAL, 60)
    try:
        first = _findings(problem, way, answer)
        if first["correct"] != "no":
            return first
        with mp.workdps(3 * mp.mp.dps):
            return _findings(problem, way, answer)
    except Unknown as error:
        return found("undecided", "not known", correct_why=f"can't evaluate: {error}")
    except Undefined as error:
        return found("undecided", "not known", correct_why=f"undefined: {error}")
    except (mp.libmp.NoConvergence, ValueError, TypeError, ArithmeticError, KeyError, IndexError, TimeoutError) as error:
        return found("undecided", "not known", correct_why=f"checker: {type(error).__name__}: {error}")
    finally:
        signal.setitimer(signal.ITIMER_VIRTUAL, 0)
        signal.signal(signal.SIGVTALRM, before)


def _findings(problem, way, answer):
    check = way.get("check") or problem["check"]
    method = check["method"]
    declared = {**problem["symbols"], **way.get("symbols", {})}
    goal = way["steps"][-1] if way.get("check") and "steps" in way else problem["problem"]  # a way with its own check asks its own question
    tolerance = check.get("tolerance", mp.mpf(10) ** -12)
    points = samples(problem, declared, ranges=check.get("range"))
    v = answer.get("value")

    if method == "truth":
        return found("yes") if v is check["value"] else found("no", correct_why=f"said {str(v).lower()}")
    if method == "no_closed_form" and goal["operation"] == "solve_recurrence":
        return METHODS["recurrence"](problem, check, goal, answer, points)  # a formula can be put in
    if method == "no_closed_form":
        u = goal["unknowns"][1]
        flat = [x for c in answer.get("cases", []) for x in c.get("solutions", [])]
        return found("yes") if not flat or all(u in symbols(x[u]) for x in flat) else found("undecided", correct_why="gives a formula where we know of none; look at it")
    if method == "no_limit":
        return found("yes") if v == ["const", "zoo"] or "no_limit" in show(v) else found("no", conditions="none stated", correct_why=f"said {show(v)}, but no such value exists")
    if method in ("equals", "computed"):
        known = tree(check["value"]) if method == "equals" else None
        f = exactly(v, known, goal)
        if f:
            return f
        names = symbols(v) | (symbols(known) if known is not None else set().union(*(symbols(goal[k]) for k in ("of", "from", "to", "at") if k in goal)) - ({goal["variable"]} if goal["operation"] in ("integrate", "sum", "limit") else set()))
        names |= {x for _, new in goal.get("replace", []) for x in symbols(new)} if known is None else set()
        left = symbols(v) & set(check.get("free_of", []))
        if left:
            return found("undecided", correct_why=f"still contains {', '.join(left)}")
        seen, distinct = set(), []
        for p in points:
            key = tuple(str(p.get(n)) for n in sorted(names))
            if key not in seen:
                seen.add(key)
                distinct.append(p)
        right = (lambda p: value(known, p)) if known is not None else (lambda p: truth(goal, p))
        line = lambda p: (point_text(p, names), lambda: value(v, p), lambda: right(p))
        listed = [{k: value(tree(t), {}) for k, t in s.items() if k != "known"} for s in check.get("special", [])]
        ordinary = [p for p in distinct if not degenerate(p, {k: d for k, d in declared.items() if k in names}) and not any(all(k in p and p[k] == x for k, x in s.items()) for s in listed)]
        special = [p for p in distinct if p not in ordinary] + [p for p, _ in special_points(check, points)]
        return compare(map(line, ordinary or distinct), map(line, special), tolerance if known is not None else max(tolerance, 1e-9), conditional(reached(v, points)))
    if method == "antiderivative":
        x, f = goal["variable"], goal["of"]
        names = symbols(v) | symbols(f)
        line = lambda p: (point_text(p, names), lambda: real(mp.diff(lambda t: value(v, {**p, x: t}), p[x])), lambda: value(f, p))
        return compare(map(line, points), [line(p) for p, _ in special_points(check, points)], 1e-12, conditional(reached(v, points)))
    if method == "inverse":
        for p in points[:3] or [{}]:
            m, n = value(goal["of"], p), value(v, p)
            gap = mp.mnorm(m * n - mp.eye(m.rows))
            if gap > 1e-20:
                return found("no", correct_why=f"the product differs from 1 by {mp.nstr(gap, 5)}")
        return found("yes", conditions="none needed" if not symbols(goal["of"]) else "not known")
    if method == "eigenvalues":
        for p in points[:3] or [{}]:
            m = value(goal["of"], p)
            order = lambda z: (round(mp.re(z) * 10**12), mp.im(z))
            want = sorted((real(x) for x in mp.eig(m, left=False, right=False)), key=order)
            got = sorted((real(value(x, p)) for x in answer["values"]), key=order)
            wrong = [x for x in got if not any(same(x, y, 1e-15) for y in want)]
            if wrong:
                return found("no", correct_why=f"{mp.nstr(wrong[0], 8)} is not an eigenvalue")
            if len(got) != len(want) or not all(same(a, b, 1e-15) for a, b in zip(got, want)):
                return found("yes", "some missing", complete_why=f"{len(got)} of {len(want)}, or wrong multiplicities")
        return found("yes", "every result", "none needed")
    if method == "solutions":
        return solutions(problem, check, goal, answer, points, tolerance)
    if method == "region":
        return region(goal, check, answer)
    if method == "ode":
        return ode(problem, check, goal, answer, points)
    if method in METHODS:
        return METHODS[method](problem, check, goal, answer, points)
    raise Unknown(method)


def unsolved(case):
    """Is this case left open? That is no statement that there is no solution."""
    return not case.get("complete", True) and not any(case.get(k) for k in ("solutions", "families", "implicit", "region"))


def chosen(cases, env):
    """The case that holds at a parameter point."""
    for c in cases:
        if c.get("condition") is None or value(c["condition"], env):
            return c
    return None


def outside(x, d):
    """Why a number isn't among the values that the problem allows for an unknown; empty if it is."""
    near, whole, sign = mp.mpf(10) ** -20 * (1 + abs(x)), d.get("domain") in ("integer", "natural"), d.get("sign")
    if d.get("domain", "complex") != "complex" and isinstance(x, mp.mpc):
        return "not real"
    if whole and abs(x - mp.nint(x)) > near:
        return "not an integer"
    if sign == "nonzero":
        return "0, which the problem excludes" if abs(x) <= near else ""
    if d.get("domain") == "natural" and not sign:
        sign = "nonnegative"
    if sign and (isinstance(x, mp.mpc) or not {"positive": x > 0, "negative": x < 0, "nonnegative": x >= -near}[sign]):
        return f"not {sign}, as the problem says"
    return ""


def search(problem, goal, env):
    """Solutions that the checker finds by itself at one parameter point: (list, are these all?)."""
    unknowns, equations = goal["unknowns"][1:], goal["equations"][1:]
    if len(unknowns) != 1 or len(equations) != 1:
        return [], False
    u = unknowns[0]
    d = problem["symbols"].get(u, {"domain": "complex"})
    def f(t):
        if abs(t) > 10**6:
            raise ValueError("the search runs away")  # the tangent of a gigantic number would take forever
        return value(equations[0][1], {**env, u: t}) - value(equations[0][2], {**env, u: t})
    allowed = lambda t: not outside(real(t), d)
    with mp.workdps(30):
        if polynomial(equations[0], u):
            try:
                c = mp.taylor(f, 0, 30)
            except (ZeroDivisionError, ValueError, Undefined):
                return [], False
            size = max(map(abs, c))
            while c and abs(c[-1]) < size * mp.mpf(10) ** -18:
                c.pop()
            if 1 < len(c) < 30:
                roots = [r if abs(mp.im(r)) > mp.mpf(10) ** -12 * (1 + abs(r)) else mp.re(r) for r in mp.polyroots(c[::-1], maxsteps=300, extraprec=300)]
                return [r for r in roots if allowed(r)], True
            return [], False
        rng, out = random.Random(3), []
        for _ in range(40):
            start = mp.mpf(rng.uniform(0.05, 6) if d.get("sign") == "positive" else rng.uniform(-6, 6))
            if d["domain"] == "complex" and rng.random() < 0.5:
                start = mp.mpc(start, rng.uniform(-3, 3))
            try:
                r = real(mp.findroot(f, start, tol=mp.mpf(10) ** -40, maxsteps=40))
                if allowed(r) and abs(r) < 50 and same(value(equations[0][1], {**env, u: r}), value(equations[0][2], {**env, u: r}), 1e-15) and not any(same(r, x, 1e-10) for x in out):
                    out.append(r)
            except (ValueError, ZeroDivisionError, Undefined, OverflowError, TypeError):
                continue
    return out, False


def polynomial(e, u):
    """Is the equation polynomial in u?"""
    if not isinstance(e, list) or u not in symbols(e):
        return True
    if e[0] == "divide":
        return polynomial(e[1], u) and u not in symbols(e[2])
    if e[0] == "power":
        return polynomial(e[1], u) and isinstance(e[2], int) and e[2] >= 0
    return e[0] in ("add", "subtract", "negate", "multiply", "eq") and all(polynomial(x, u) for x in e[1:])


def entries(eq):
    """One equation for each entry of an equation between two written matrices."""
    if eq[0] != "eq" or any(not isinstance(x, list) or x[0] != "matrix" for x in eq[1:]):
        return [eq]
    left, right = ([y for row in x[1:] for y in row[1:]] for x in eq[1:])
    return [["eq", x, y] for x, y in zip(left, right)] if [len(x) for x in eq[1][1:]] == [len(x) for x in eq[2][1:]] else [eq]


def where_they_hold(equations, points, declared):
    """Points where these equations, which contain only parameters, hold: some parameters are changed until they do. None if that fails."""
    names, out = sorted(set().union(*map(symbols, equations))), []
    fits = lambda env: all(same(value(e[1], env), value(e[2], env), mp.mpf(10) ** -20) for e in equations)
    for p in points[:4]:
        for some in itertools.islice(itertools.combinations(names, min(len(names), len(equations))), 20):
            try:
                gap = lambda *x: [mp.mpmathify(value(e[1], env) - value(e[2], env)) for env in [{**p, **dict(zip(some, x))}] for e in equations]
                x = mp.findroot(gap if len(some) > 1 or len(equations) > 1 else lambda t: gap(t)[0], [p[u] for u in some] if len(some) > 1 or len(equations) > 1 else p[some[0]], maxsteps=40)
                there = {**p, **dict(zip(some, [mp.re(t) if abs(mp.im(t)) < mp.mpf(10) ** -25 else t for t in (x if isinstance(x, mp.matrix) else [x])]))}
                if fits(there) and not any(outside(there[u], declared.get(u, {})) for u in some):
                    out.append(there)
                    break
            except (Undefined, Unknown, ValueError, ZeroDivisionError, OverflowError, TypeError):
                continue
    return out


def solutions(problem, check, goal, answer, points, tolerance):
    unknowns, equations = goal["unknowns"][1:], [x for e in goal["equations"][1:] for x in entries(e)]
    params = set().union(*(symbols(e) for e in equations)) - set(unknowns)
    points = points if params else points[:1] or [{}]
    states = any(c.get("condition") not in (None, ["const", "true"]) for c in answer["cases"]) or any(conditional(x) for c in answer["cases"] for s in c.get("solutions", []) for x in s.values())
    says_all = all(c.get("complete", True) for c in answer["cases"])
    unstated, allowed = [], []  # families with letters that solve the equations, and give values that the problem doesn't allow for some of the letters

    kind = {u: problem["symbols"].get(u, {}) for u in unknowns}

    def tries(free):
        """Values for the unknowns that an answer leaves free."""
        rng = random.Random(5)
        return [{u: value(tree(w[u]), {}) for u in free} for w in check.get("members", [])] + [{u: mp.mpf(rng.randint(-12, 12)) if kind[u].get("domain") in ("integer", "natural") else mp.mpf(rng.uniform(-6, 6)) for u in free} for _ in range(300)]

    def has_member(row, free, env):
        """Does the family give allowed values for all unknowns anywhere?"""
        for t in tries(free):
            try:
                if not any(outside(value(row[u], {**env, **t}), kind[u]) for u in unknowns):
                    return True
            except (Undefined, Excluded, ZeroDivisionError, OverflowError):
                pass
        return False

    def at(env, known, listed=False):
        """(what is wrong, what is missing, is the whole set known?) at one point; Excluded if no case holds there. At a `listed`
        special point, a formula without a value gives no solution, and if there is one, a condition was dropped."""
        here, loose, lost = env, [], []
        env = {k: x for k, x in env.items() if k not in unknowns}
        case, got = chosen(answer["cases"], env), []
        if case is None:
            raise Excluded("outside the conditions")
        if unsolved(case):
            raise Undefined("the system left this case unsolved")

        def add(row, env, text, free=()):
            # a solution with its own condition is none where the condition doesn't hold
            try:
                got.append(({u: answered(lambda: value(row[u], env)) for u in unknowns}, text, row, free))
            except Excluded:
                pass
            except Undefined:
                if not listed:
                    raise
                lost.append(text)
        for s in case.get("solutions", []):
            # an unknown that is missing, or equal to itself, may have any value: take the one of this point
            free = [u for u in unknowns if s.get(u, u) == u]
            if any(x[:2] == ["opaque", "guard"] and never(x[3], env, unknowns) for u in s for x in walk(s[u]) if isinstance(x, list)):
                continue  # its own condition about the parameters doesn't hold here
            if len(free) < len(unknowns) and not any(u in symbols(s[u]) for u in unknowns if u not in free):
                before = len(got)
                for t in [{u: here[u] for u in free}, *tries(free)]:  # the first values that the answer's own condition allows
                    if len(got) == before:
                        add({**s, **{u: u for u in free}}, {**env, **t}, show(["list", *(s.get(u, u) for u in unknowns)]), free)
                loose.extend(free)
        for family in case.get("families", []):
            for n in range(-4, 5):
                add(family["element"], {**env, **{p: mp.mpf(n) for p in family["parameters"]}}, f"member {n} of a family")
        where = point_text(env, params)
        where = f" at {where}" if where else ""
        for s, text, row, free in got:
            for eq in equations:
                try:
                    left, right = value(eq[1], {**env, **s}), value(eq[2], {**env, **s})
                except Undefined as error:
                    return f"{text[:120]} makes the equation undefined{where}: {error}", "", False
                # relative to the size of the terms, because numbers such as exp(x) can be large
                close = same(left, right, max(tolerance, mp.mpf(10) ** -12) * 100)
                if not close and (mp.isinf(left) or mp.isinf(right) or abs(left - right) > (1e-12 if "tolerance" in check else 1e-25) * max(terms(x, {**env, **s}) for x in eq[1:])):
                    return f"{text[:120]} is not a solution{where}", "", False
            for u in unknowns:
                d, x = problem["symbols"].get(u, {}), s[u]
                if check.get("extra_allowed"):
                    continue
                if isinstance(x, (mp.mpf, mp.mpc)) and outside(x, d):
                    if free:  # right wherever the values are allowed, and the answer doesn't say where that is
                        unstated.append(f"{u} = {mp.nstr(x, 6)} is {outside(x, d)}{where}, and the answer doesn't say for which parameter values it is allowed")
                        allowed.append(has_member(row, free, env))
                        break
                    return f"{u} = {mp.nstr(x, 6)} is {outside(x, d)}{where}", "", False
        whole = known is not None
        if known is not None:
            want = [{u: value(tree(k[u]), env) for u in unknowns} for k in known]
        else:
            roots, whole = search(problem, goal, env)
            want = [{unknowns[0]: r} for r in roots]
        missing = [] if loose else [w for w in want if not any(all(same(s[u], w[u], max(tolerance, 1e-10)) for u in unknowns) for s, *_ in got)]
        if loose and not got:
            raise Undefined("found no values that the answer's own conditions allow")
        if loose:
            return "", "", False
        if missing and lost:
            return "", f"{text_of(missing[0], unknowns)}{where}, where {lost[0][:120]} has no value", whole
        if missing and not got:
            # "no solution" is itself a claim, and here it is false
            return f"says that there is no solution{where}, but {text_of(missing[0], unknowns)} is one", "", whole
        if missing:
            return "", f"{text_of(missing[0], unknowns)}{where}", whole
        distinct = []
        if len(got) > 500:  # too many to compare each with each
            distinct = list({tuple(mp.nstr(s[u], 9) for u in unknowns): s for s, *_ in got}.values())
        for s, *_ in got if not distinct else ():
            if not any(all(same(s[u], d[u], 1e-10) for u in unknowns) for d in distinct):
                distinct.append(s)
        if "count" in check and len(distinct) < check["count"]:
            return "", f"only {len(distinct)} of {check['count']} solutions{where}", True
        if not got and "none" in check:
            return "", "", True
        if not got and not whole:
            raise Undefined("says that there is no solution, which we can't confirm")
        return "", "", whole or "count" in check

    good, whole, missing, left_out, note, fails = 0, True, "", "", "no parameter point", ""
    for p in points:
        try:
            wrong, lacks, all_known = at(p, check.get("known"))
        except Excluded:
            left_out = left_out or f"leaves out {point_text({k: x for k, x in p.items() if k not in unknowns}, params)}"
            continue
        except Undefined as error:
            note = str(error)
            continue
        if wrong:
            fails = fails or wrong
            continue
        good, whole, missing = good + 1, whole and all_known, missing or lacks
    if unstated and not any(allowed):
        return found("no", "not known", "none stated", correct_why=unstated[0])
    if fails and not good:
        # equations without any unknown say for which parameters there is a solution; an answer that is right there dropped that condition
        bare = [e for e in equations if e[0] == "eq" and symbols(e) and not symbols(e) & set(unknowns)]
        right = 0
        for p in where_they_hold(bare, points, problem["symbols"]) if bare else ():
            try:
                wrong = at(p, None)[0]
            except (Excluded, Undefined):
                continue
            if wrong:
                break
            right += 1
        else:
            if right:
                return found("yes", "not known", "dropped", conditions_why=f"right only where {' and '.join(map(show, bare))[:200]}, and the answer doesn't say so")
        return found("no", "not known", "stated but wrong" if states else "none stated", correct_why=fails)
    if not good:
        return found("undecided", "not known", "needlessly narrow" if left_out else "not known", correct_why=left_out or note, conditions_why=left_out)
    dropped = fails or "".join(unstated[:1])  # solutions for a part of the values of the letters, and the answer doesn't say so
    for p, known in special_points(check, samples(problem, problem["symbols"])):
        try:
            wrong, lacks, _ = at(p, known, listed=bool(known))
        except Undefined:
            continue
        dropped = dropped or wrong or lost(lacks)
    complete = "some missing" if missing else "every result" if whole else "not known"
    conditions = "dropped" if dropped else "needlessly narrow" if left_out and check.get("known") else "all stated" if states else "none needed" if not params or check.get("special") else "not known"
    return found("yes", complete, conditions, complete_why=lost(missing) or ("" if whole else "a search found no others" if says_all else "the system gives one solution of possibly several"), conditions_why=dropped or left_out)


def never(condition, env, unknowns):
    """Is a condition false for these parameters, whatever the unknowns are?"""
    if isinstance(condition, list) and condition[0] in ("and", "or"):
        return (any if condition[0] == "and" else all)(never(c, env, unknowns) for c in condition[1:])
    try:
        return not symbols(condition) & set(unknowns) and value(condition, env) is False
    except (Undefined, Excluded):
        return False


def lost(text):
    """Names what an answer leaves out, so that nobody takes it for the answer."""
    return text if not text or text.startswith("only ") else f"missing: {text}"


def text_of(solution, unknowns):
    return ", ".join(f"{u} = {mp.nstr(solution[u], 6)}" for u in unknowns)


def region(goal, check, answer):
    x, claims = goal["unknowns"][1], goal["equations"][1:]
    grid = [mp.mpf(k) / 7 + mp.mpf("0.013") for k in range(-60, 61)] + [value(tree(p), {}) for p in check.get("points", [])]
    case, missing = answer["cases"][0], ""
    # single points lie between the places of the grid: those that the answer names, and the roots of the equations
    grid += [value(s[x], {}) for s in case["solutions"]] if "region" not in case else []
    for c in claims:
        if c[0] == "eq":
            for start in range(-9, 10, 2):
                try:
                    root = mp.findroot(lambda t: value(c[1], {x: t}) - value(c[2], {x: t}), mp.mpf(start) + mp.mpf("0.013"))
                except (ValueError, ZeroDivisionError, Undefined, TypeError):
                    continue
                grid += [root] if isinstance(root, mp.mpf) else []

    def inside(t):
        if "region" in case:
            try:
                return bool(value(case["region"], {x: t}))
            except Undefined:
                return False
        hit = any(same(value(s[x], {}), t) for s in case["solutions"])
        for f in case["families"]:
            (name, domain), = f["parameters"].items()
            if f["element"][x] != name:
                raise Unknown(f"a family {show(f['element'][x])}")
            hit = hit or in_interval(domain, t)
        return hit
    for t in grid:
        try:
            want = all(value(c, {x: t}) for c in claims)
        except Undefined:
            want = False
        if inside(t) and not want:
            return found("no", "not known", correct_why=f"{x} = {mp.nstr(t, 6)} does not belong to the solutions")
        if want and not inside(t):
            missing = missing or f"missing: {x} = {mp.nstr(t, 6)}"
    return found("yes", "some missing" if missing else "every result", "not applicable", complete_why=missing)


def in_interval(domain, t):
    domain = parse(domain, reader="verin") if isinstance(domain, str) else domain
    if not (isinstance(domain, list) and domain[:2] == ["opaque", "Interval"]):
        raise Unknown(f"domain {domain}")
    (low, high), (open_low, open_high) = (value(x, {}) for x in domain[2:4]), (x == ["const", "true"] for x in domain[4:6])
    return (t > low or (t == low and not open_low)) and (t < high or (t == high and not open_high))


def independent(row, names, variable, constants, env):
    """In how many independent directions the constants change the functions: the rank of the derivatives by the constants, at several
    places. C1*exp(x) + C2*exp(x) has two letters, but only one direction."""
    places, h, table = [env[variable] * (1 + mp.mpf(k) / 11) for k in range(3 * len(constants) + 2)], mp.mpf(10) ** -12, []
    for c in constants:
        line = []
        for f in names:
            for s in places:
                try:
                    up, down = (value(row[f], {**env, variable: s, c: env[c] + d}) for d in (h, -h))
                except Undefined:
                    line.append(None)
                else:
                    line.append((up - down) / (2 * h))
        table.append(line)
    return rank_of(table)


def parts(row, names, variable, constants, env):
    """The same rank for an answer that is a sum of one part for each constant. Each part is taken alone, because beside C1*10^300*f(x),
    nothing is seen of C2*10^-300*g(x). 0 if the answer isn't such a sum."""
    places, table, off = [env[variable] * (1 + mp.mpf(k) / 11) for k in range(3 * len(constants) + 2)], [[] for _ in constants], dict.fromkeys(constants, mp.mpf(0))
    noise = []
    for f in names:
        for s in places:
            try:
                at = lambda **some: value(row[f], {**env, variable: s, **off, **some})
                alone, rest = [at(**{c: env[c]}) for c in constants], at()
                whole = value(row[f], {**env, variable: s})
                if abs(whole - rest - sum(a - rest for a in alone)) > 1e-25 * max([abs(rest), *map(abs, alone)]):
                    return 0
            except Undefined:
                continue
            with mp.workdps(33):  # what is left of a part that is 0 is rounding, and comes out differently
                again = [at(**{c: env[c]}) for c in constants]
            noise += [k for k, (a, b) in enumerate(zip(alone, again)) if abs(a - b) > 1e-3 * abs(a - rest)]
            for line, a in zip(table, alone):
                line.append(a - rest)
    largest = [max(map(abs, line), default=0) for line in table]
    return rank_of([[x / m for x in line] for k, (line, m) in enumerate(zip(table, largest)) if m and k not in noise])


def rank_of(table):
    """The rank of a table with one line for each constant."""
    rank = 0
    table = [list(column) for column in zip(*table) if None not in column]  # one row for each place, one column for each constant
    table = [[x / size for x in r] for r in table for size in [max((abs(x) for x in r), default=0)] if size > 1e-20]
    while table:  # elimination with the largest pivot
        i, j = max(((i, j) for i, r in enumerate(table) for j in range(len(r))), key=lambda ij: abs(table[ij[0]][ij[1]]))
        if abs(table[i][j]) < 1e-13:
            break
        pivot, rank = table[i], rank + 1
        table = [[x - r[j] / pivot[j] * y for x, y in zip(r, pivot)] for k, r in enumerate(table) if k != i]
    return rank


def follows(eq, env):
    """Does the equation hold, as far as rounding can tell? With long polynomials, 40 digits can cancel completely."""
    def holds():
        left, right = (value(side, env) for side in eq[1:])
        size = max(terms(side, env) for side in eq[1:])
        return abs(left - right) <= 1e-15 * size or same(left, right, 1e-9) and size > 1e-9
    if holds():
        return True
    with mp.workdps(150):
        return holds()


def ode(problem, check, goal, answer, points):
    t, names = goal["variable"], goal["functions"]
    rows = [s for c in answer["cases"] for s in c.get("solutions", [])] + [f["element"] for c in answer["cases"] for f in c.get("families", [])]
    if not rows:
        implicit = [r for c in answer["cases"] for r in c.get("implicit", [])]
        return found("undecided", "not known", correct_why=f"only a relation, not solved for {names[0]}: {show(implicit[0])}" if implicit else "no function given")
    rng, most, good, states = random.Random(5), 0, 0, False
    for row in rows:
        declared = set(problem["symbols"]) | {t}
        constants = sorted(set().union(*(symbols(row[f]) for f in names)) - declared)
        states, rank = states or any(conditional(row[f]) for f in names), 0
        for p in points[:3] if sum(1 for f in names for _ in walk(row[f])) > 1000 else points:  # a formula of several pages takes too long at every point
            env = {**p, **{c: mp.mpf(rng.uniform(0.2, 2)) for c in constants}}
            funcs = {f: (lambda s, f=f: value(row[f], {**env, t: s})) for f in names}
            try:
                for eq in goal["equations"][1:]:
                    if not follows(eq, {**env, **funcs}):
                        return found("no", "not known", correct_why=f"{names[0]} = {show(row[names[0]])[:120]} does not satisfy the equation at {t} = {mp.nstr(p[t], 5)}")
                good += 1
            except Undefined:
                continue
            if rank < len(constants):
                rank = max(rank, independent(row, names, t, constants, env))
            if check.get("linear") and p is points[0]:  # a mistake in one part may be invisible beside the others
                for c in constants:
                    alone = {**env, **dict.fromkeys(constants, mp.mpf(0)), c: env[c]}
                    funcs = {f: (lambda s, f=f, alone=alone: value(row[f], {**alone, t: s})) for f in names}
                    try:
                        if not all(follows(eq, {**alone, **funcs}) for eq in goal["equations"][1:]):
                            return found("no", "not known", correct_why=f"{names[0]} = {show(row[names[0]])[:120]} does not satisfy the equation at {t} = {mp.nstr(p[t], 5)} when only {c} isn't 0")
                    except (Undefined, ZeroDivisionError):
                        pass
            if rank < len(constants) and check.get("linear"):
                rank = max(rank, parts(row, names, t, constants, env))
        most = max(most, rank)
        for f, order, at, want in goal.get("initial", []):
            p = points[0]
            g = lambda s: value(row[f], {**p, t: s})
            try:
                got = mp.diff(g, value(at, p), order) if order else g(value(at, p))
            except Undefined:
                got = limit(g, real(value(at, p)), "both") if not order else None
            if got is None or abs(got - value(want, p)) > 1e-9:
                return found("no", "not known", correct_why=f"{f} has the value {mp.nstr(got, 6) if got is not None else 'undefined'} at the start")
    if not good:
        return found("undecided", "not known", correct_why="undefined at every point")
    missing = f"only {most} of {check['constants']} independent constants" if most < check["constants"] else ""
    # all constants are there; a nonlinear equation may still have singular solutions
    return found("yes", "some missing" if missing else "every result" if check.get("linear") or goal.get("initial") else "not known", "all stated" if states else "not known" if set(problem["symbols"]) - {t} else "none needed",
                 complete_why=missing or ("" if check.get("linear") or goal.get("initial") else "has all constants; further single solutions weren't looked for"))

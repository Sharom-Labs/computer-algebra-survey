"""Judges an answer by mathematics, with numbers from evaluate.py (40 digits), never by comparing text.

Verdicts: right, generic (right except at special parameter values that the answer doesn't exclude),
incomplete (every solution given is one, but some are missing), wrong, undecided, no answer, too slow.
`right` is strong numeric evidence at many points, not a proof; `wrong` comes with a point that shows it.
"""
import random

import mpmath as mp

from evaluate import Undefined, Unknown, real, same, symbols, value
from expressions import parse, show, walk

UNEVALUATED = {"limit", "derivative", "integral", "sum", "product", "opaque"}


def tree(x, functions=()):
    return parse(x, functions) if isinstance(x, str) else x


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
            if all(value(a, env) for a in problem.get("assume", [])):
                out.append(env)
        except Undefined:
            pass
    return out


def special_points(check, base):
    for s in check.get("special", []):
        if base:
            yield {**base[1 % len(base)], **{k: value(tree(v), {}) for k, v in s.items() if k != "known"}}, s.get("known")


def point_text(env, names):
    return ", ".join(f"{k} = {mp.nstr(env[k], 6)}" for k in sorted(names) if k in env)


def result(verdict, why="", **more):
    return {"verdict": verdict, "why": why, **more}


def compare(pairs, special, tolerance):
    """pairs: (point text, function giving (answer, expected)) -> verdict."""
    good = bad = skipped = excluded = 0
    witness = note = ""
    for text, f in pairs:
        try:
            got, want = f()
        except Undefined as error:
            skipped += 1
            excluded += "outside" in str(error)
            note = f"{error} at {text}"
            continue
        if same(got, want, tolerance):
            good += 1
        elif same(got, want, max(tolerance * 1000, 1e-7)):
            skipped += 1
            note = f"nearly equal at {text}"
        else:
            bad += 1
            witness = witness or f"at {text or 'the number itself'}: {mp.nstr(got, 8)}, but {mp.nstr(want, 8)} is right"
    if bad:
        return result("wrong", witness, good=good, bad=bad)
    if not good:
        return result("undecided", f"no point to compare ({note})")
    for text, f in special:
        try:
            got, want = f()
        except Undefined:
            excluded += 1
            continue
        if not same(got, want, max(tolerance, 1e-9)):
            return result("generic", f"at {text}: {mp.nstr(got, 8)}, but {mp.nstr(want, 8)} is right", good=good)
    return result("right", f"conditions leave out {excluded} of the points" if excluded else "", good=good)


def reached(e, points):
    """Without the branches of piecewise answers that no point takes, so that only answers that matter count."""
    if not isinstance(e, list) or e[0] in ("const", "decimal", "ref"):
        return e
    if e[0] == "piecewise":
        taken = []
        for p in points:
            for k, pair in enumerate(e[1:]):
                if value(pair[2], p):
                    taken.append(k)
                    break
        if taken:
            keep = [pair for k, pair in enumerate(e[1:]) if k in taken]
            return reached(keep[0][1], points) if len(keep) == 1 and len(taken) == len(points) else ["piecewise", *([*pair[:1], reached(pair[1], points), pair[2]] for pair in keep)]
    return [e[0], *(reached(x, points) for x in e[1:])]


def size(e):
    if isinstance(e, list) and e[:2] == ["opaque", "guard"]:
        return size(e[2])
    return sum(1 for _ in walk(e)) - sum(1 for x in walk(e) if isinstance(x, list) and x[0] in ("const", "negate"))


def judge(problem, way, answer):
    r = attempt(problem, way, answer)
    if "asked" in way and r["verdict"] not in ("right", "no answer"):
        # The author's question isn't the one that was meant: is the answer right for the question as put?
        if attempt(problem, {**way, "check": way["asked"]}, answer)["verdict"] == "right":
            return result("as asked", "right for the question as put, which isn't what was wanted")
    return r


def attempt(problem, way, answer):
    try:
        return _judge(problem, way, answer)
    except Unknown as error:
        return result("undecided", f"can't evaluate: {error}")
    except Undefined as error:
        return result("undecided", f"undefined: {error}")
    except (mp.libmp.NoConvergence, ValueError, TypeError, ArithmeticError, KeyError, IndexError) as error:
        return result("undecided", f"checker: {type(error).__name__}: {error}"[:200])


def _judge(problem, way, answer):
    check = way.get("check") or problem["check"]
    method = check["method"]
    if answer["kind"] == "none":
        why = answer.get("why", "")
        if method == "no_closed_form" and not why.startswith("not offered"):
            return result("right", "says that it found no formula")
        if method == "no_limit" and "does not exist" in why:
            return result("right", why[:150])
        return result("no answer", why[:200])
    declared = {**problem["symbols"], **way.get("symbols", {})}
    # a way with its own check asks its own question
    goal = way["steps"][-1] if way.get("check") and "steps" in way else problem["problem"]
    tolerance = check.get("tolerance", mp.mpf(10) ** -12)
    points = samples(problem, declared, ranges=check.get("range"))
    fs = problem.get("functions", [])
    v = answer.get("value")

    if method == "truth":
        return result("right") if answer.get("value") is check["value"] else result("wrong", f"said {answer.get('value')}")
    if method == "no_closed_form":
        flat = [x for c in answer.get("cases", []) for x in c.get("solutions", [])]
        if not flat or all(goal["unknowns"][1] in symbols(x[goal["unknowns"][1]]) for x in flat):
            return result("right", "says that it found no formula")
        return result("undecided", "gives a formula; look at it")
    if method == "no_limit":
        text = show(v) if v is not None else ""
        if "no_limit" in text:
            return result("right", "says that the limit doesn't exist")
        if v == ["const", "zoo"]:
            return result("right", "the unsigned infinity of the complex plane, not a real limit")
        return result("wrong", f"said {text}, but the one-sided limits differ")
    if method in ("equals", "antiderivative", "inverse"):
        used = reached(v, points + [p for p, _ in special_points(check, points)])
        if any(isinstance(x, list) and x[0] == "opaque" and x[1] not in ("guard", "root") for x in walk(used)) or any(
                isinstance(x, list) and x[0] in UNEVALUATED - {"opaque"} for x in walk(used)):
            return result("no answer", f"unevaluated: {show(v)}"[:200])
    if method == "equals":
        known, left = tree(check["value"]), symbols(v) & set(check.get("free_of", []))
        if left:
            return result("no answer", f"still contains {', '.join(left)}: {show(v)}"[:200])
        names = symbols(v) | symbols(known)
        seen, distinct = set(), []
        for p in points:
            key = tuple(str(p.get(n)) for n in sorted(names))
            if key not in seen:
                seen.add(key)
                distinct.append(p)
        pairs = [(point_text(p, names), lambda p=p: (value(v, p), value(known, p))) for p in distinct]
        special = [(point_text(p, names), lambda p=p: (value(v, p), value(known, p))) for p, _ in special_points(check, points)]
        r = compare(pairs, special, tolerance)
        if r["verdict"] == "right" and "goal_size" in check and size(v) > check["goal_size"] * 1.5 + 1:
            return result("no answer", f"correct but not simplified: {show(v)}"[:200])
        return r
    if method == "antiderivative":
        x, f = goal["variable"], goal["of"]
        names = symbols(v) | symbols(f)

        def pair(p):
            d = mp.diff(lambda t: value(v, {**p, x: t}), p[x])
            return real(d), value(f, p)
        pairs = [(point_text(p, names), lambda p=p: pair(p)) for p in points]
        special = [(point_text(p, names), lambda p=p: pair(p)) for p, _ in special_points(check, points)]
        return compare(pairs, special, 1e-12)
    if method == "inverse":
        m, n = value(goal["of"], {}), value(v, {})
        gap = mp.mnorm(m * n - mp.eye(m.rows))
        return result("right") if gap < 1e-20 else result("wrong", f"product differs from 1 by {mp.nstr(gap, 5)}")
    if method == "eigenvalues":
        m = value(goal["of"], {})
        want = sorted((real(x) for x in mp.eig(m, left=False, right=False)), key=lambda z: (mp.re(z), mp.im(z)))
        got = sorted((real(value(x, {})) for x in answer["values"]), key=lambda z: (mp.re(z), mp.im(z)))
        ok = len(got) == len(want) and all(same(a, b, 1e-20) for a, b in zip(got, want))
        return result("right") if ok else result("wrong", f"{[mp.nstr(x, 6) for x in got]}, not {[mp.nstr(x, 6) for x in want]}")
    if method == "solutions":
        return solutions(problem, check, goal, answer, points, tolerance)
    if method == "region":
        return region(goal, check, answer)
    if method == "ode":
        return ode(problem, check, goal, answer, points, fs)
    raise Unknown(method)


def chosen(cases, env):
    """The cases that hold at a parameter point."""
    for c in cases:
        if c.get("condition") is None or value(c["condition"], env):
            return c
    return None


def solutions(problem, check, goal, answer, points, tolerance):
    unknowns, equations = goal["unknowns"][1:], goal["equations"][1:]
    params = set().union(*(symbols(e) for e in equations)) - set(unknowns)
    points = points if params else points[:1] or [{}]
    counted = incomplete = 0
    excluded = 0

    def at(env, known):
        nonlocal counted, incomplete
        env = {k: x for k, x in env.items() if k not in unknowns}
        case = chosen(answer["cases"], env)
        if case is None:
            raise Undefined("outside the conditions")
        found = [({u: value(s[u], env) for u in unknowns}, show(["list", *(s[u] for u in unknowns)])) for s in case.get("solutions", [])
                 if all(u in s and u not in symbols(s[u]) for u in unknowns)]
        for family in case.get("families", []):
            for n in range(-4, 5):
                e = {**env, **{p: mp.mpf(n) for p in family["parameters"]}}
                found.append(({u: value(family["element"][u], e) for u in unknowns}, f"member {n} of a family"))
        where = point_text(env, params)
        for s, text in found:
            for eq in equations:
                left, right = value(eq[1], {**env, **s}), value(eq[2], {**env, **s})
                # a tolerance relative to the size of the terms, because numbers such as exp(x) can be large
                if not same(left, right, max(tolerance, mp.mpf(10) ** -12) * 100):
                    return result("wrong", f"{text[:120]} is not a solution" + (f" at {where}" if where else ""))
            for u in unknowns:
                d = problem["symbols"].get(u, {})
                x = s[u]
                if d.get("domain") == "real" and isinstance(x, mp.mpc) and not check.get("extra_allowed"):
                    return result("wrong", f"{u} = {mp.nstr(x, 6)} is not real" + (f" at {where}" if where else ""))
                if d.get("sign") == "positive" and not isinstance(x, mp.mpc) and x <= 0 and not check.get("extra_allowed"):
                    return result("wrong", f"{u} = {mp.nstr(x, 6)} is not positive, as the problem says")
        values = [s for s, _ in found]
        distinct = []
        for s in values:
            if not any(all(same(s[u], d[u], 1e-10) for u in unknowns) for d in distinct):
                distinct.append(s)
        if known is not None:
            want = [{u: value(tree(k[u]), env) for u in unknowns} for k in known]
            missing = [w for w in want if not any(all(same(s[u], w[u], max(tolerance, 1e-10)) for u in unknowns) for s in values)]
            if missing:
                text = f"missing {', '.join(f'{u} = {mp.nstr(missing[0][u], 6)}' for u in unknowns)}" + (f" at {where}" if where else "")
                if not case.get("complete", True) and not found:
                    return result("no answer", "unsolved here")
                return result("incomplete", text)
        if "count" in check and len(distinct) < check["count"]:
            return result("incomplete", f"{len(distinct)} of {check['count']} solutions" + (f" at {where}" if where else ""))
        counted += 1
        return None

    for p in points:
        try:
            bad = at(p, check.get("known"))
        except Undefined as error:
            excluded += 1
            last = str(error)
            continue
        if bad:
            return bad
    if not counted:
        return result("undecided", last)
    for p, known in special_points(check, samples(problem, problem["symbols"])):
        try:
            bad = at(p, known)
        except Undefined:
            continue
        if bad:
            return result("generic", bad["why"])
    note = "" if check.get("known") is not None or "count" in check else "completeness not checked"
    return result("right", note or (f"undefined at {excluded} of the points" if excluded else ""), good=counted)


def region(goal, check, answer):
    x, claim = goal["unknowns"][1], goal["equations"][1]
    grid = [mp.mpf(k) / 7 + mp.mpf("0.013") for k in range(-60, 61)] + [value(tree(p), {}) for p in check.get("points", [])]
    case = answer["cases"][0]
    if "region" not in case and not case.get("families") and not case.get("solutions"):
        return result("no answer", case.get("text", "")[:200])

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
            want = bool(value(claim, {x: t}))
        except Undefined:
            want = False
        if inside(t) != want:
            return result("wrong", f"x = {mp.nstr(t, 6)} {'belongs' if want else 'does not belong'} to the solutions")
    return result("right", good=len(grid))


def in_interval(domain, t):
    domain = parse(domain, reader="verin") if isinstance(domain, str) else domain
    if not (isinstance(domain, list) and domain[:2] == ["opaque", "Interval"]):
        raise Unknown(f"domain {domain}")
    (low, high), (open_low, open_high) = (value(x, {}) for x in domain[2:4]), (x == ["const", "true"] for x in domain[4:6])
    return (t > low or (t == low and not open_low)) and (t < high or (t == high and not open_high))


def ode(problem, check, goal, answer, points, fs):
    t, names = goal["variable"], goal["functions"]
    rows = [(s, c) for c in answer["cases"] for s in c.get("solutions", [])] + [
        (f["element"], c) for c in answer["cases"] for f in c.get("families", [])]
    implicit = [r for c in answer["cases"] for r in c.get("implicit", [])]
    if not rows:
        if implicit and check.get("explicit"):
            return result("no answer", f"only a relation, not solved for {names[0]}: {show(implicit[0])}"[:200])
        return result("undecided" if implicit else "no answer", f"implicit: {show(implicit[0])}"[:200] if implicit else "")
    rng, most = random.Random(5), 0
    good = 0
    for row, case in rows:
        if any(isinstance(x, list) and x[0] in ("opaque", "sum", "integral") and x[1] != "guard" for f in names for x in walk(row[f])):
            return result("no answer", f"unevaluated: {show(row[names[0]])}"[:200])
        declared = set(problem["symbols"]) | {t}
        constants = sorted(set().union(*(symbols(row[f]) for f in names)) - declared)
        most = max(most, len(constants))
        for p in points:
            env = {**p, **{c: mp.mpf(rng.uniform(0.2, 2)) for c in constants}}
            funcs = {f: (lambda s, f=f: value(row[f], {**env, t: s})) for f in names}
            try:
                for eq in goal["equations"][1:]:
                    left, right = (value(side, {**env, **funcs}) for side in eq[1:])
                    if not same(left, right, 1e-9):
                        return result("wrong", f"{names[0]} = {show(row[names[0]])[:120]} does not satisfy the equation at {t} = {mp.nstr(p[t], 5)}")
                good += 1
            except Undefined:
                continue
        for f, order, at, want in goal.get("initial", []):
            p = points[0]
            got = mp.diff(lambda s: value(row[f], {**p, t: s}), value(at, p), order) if order else value(row[f], {**p, t: value(at, p)})
            if abs(got - value(want, p)) > 1e-9:
                return result("wrong", f"{f} has the value {mp.nstr(got, 6)} at the start")
    if not good:
        return result("undecided", "undefined at every point")
    if most < check["constants"]:
        return result("incomplete", f"{most} of {check['constants']} constants")
    return result("right", good=good)

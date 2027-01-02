"""recurrence: puts a formula into the recurrence and the start values. Fields: `from` and `terms`, the places that are tried; `constants`,
how many free ones a general solution has; `count`, how many solutions there are."""
import random

import mpmath as mp
from check import answered, conditional, found, point_text
from evaluate import Undefined, real, same, symbols, value
from expressions import show
from matrix_rank import rank


def _recurrence(problem, check, goal, answer, points):
    """Puts the formula into the recurrence from n = `from` on, and into the start values; counts free `constants`."""
    n, names = goal["variable"], goal["functions"]
    rows = [answer["value"] if isinstance(answer["value"], dict) else {names[0]: answer["value"]}] if answer["kind"] == "value" else [s for c in answer["cases"] for s in c.get("solutions", [])]
    if not rows:
        return found("no", "not known", correct_why="says that there is no solution")
    first, wanted = check.get("from", 0), check.get("constants", 0)
    declared, rng, most, states = set(problem["symbols"]) | {n}, random.Random(7), 0, False
    points = points or [{}]
    for row in rows:
        constants = sorted(set().union(*(symbols(row[f]) for f in names)) - declared)
        states = states or any(conditional(row[f]) for f in names)
        good, seen = 0, set()
        for p in points[:6]:
            p = {k: x for k, x in p.items() if k != n}
            key = str(sorted(p.items()))
            if key in seen:
                continue
            seen.add(key)
            env = {**p, **{c: mp.mpf(rng.uniform(0.3, 2)) for c in constants}}
            f = {g: (lambda k, g=g: real(answered(lambda: value(row[g], {**env, n: k})))) for g in names}
            for g, _, place, want in goal.get("initial", []):
                at, right = value(place, env), value(want, env)
                try:
                    got = f[g](at)
                except Undefined as error:
                    return found("no", "not known", correct_why=f"{g}({mp.nstr(at, 6)}) has no value: {error}")
                if not same(got, right, 1e-10):
                    return found("no", "not known", correct_why=f"{g}({mp.nstr(at, 6)}) is {mp.nstr(got, 8)}, not {mp.nstr(right, 8)}")
            for k in range(first, first + check.get("terms", 12)):
                for eq in goal["equations"][1:]:
                    try:
                        left, right = (value(side, {**env, **f, n: mp.mpf(k)}) for side in eq[1:])
                    except Undefined as error:
                        return found("no", "not known", correct_why=f"no value at {n} = {k}: {error}")
                    if not same(left, right, 1e-10):
                        return found("no", "not known", correct_why=f"{show(row[names[0]])[:120]} doesn't satisfy the recurrence at {n} = {k}" + (f", {point_text(p, p)}" if p else ""))
                good += 1
            if constants:  # constants that only look different don't count twice
                at = [first + j for j in range(len(constants) + 3)]
                slopes = mp.matrix([[mp.diff(lambda t: value(row[g], {**env, c: t, n: mp.mpf(k)}), env[c]) for c in constants] for g in names for k in at])
                most = max(most, rank(slopes))
        if not good:
            raise Undefined("no point to compare")
    missing = f"only {most} of {wanted} free constants" if most < wanted else f"only {len(rows)} of {check['count']} solutions" if len(rows) < check.get("count", 1) else ""
    return found("yes", "some missing" if missing else "every result", "all stated" if states else "none needed", complete_why=missing)


METHODS = {"recurrence": _recurrence}

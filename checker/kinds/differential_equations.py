"""Judges solutions of ordinary and partial differential equations, of systems, and of eigenvalue problems, by substitution.

differential: fields of the check
    constants   dimension of the set of solutions of an ordinary equation or system (0 if the conditions fix the solution)
    general     for a partial equation: one right general solution, {"u": "F(x - t)"}; only its generality is used
    none        true if there is no solution
    also        single solutions that have to be in the answer, [{"y": "0"}]
    special     values of parameters where the answer also has to hold, and to stay general, [{"a": "w"}]
The problem gives its conditions as `initial` (see solve_ode), or as relations in `conditions`:
    u(x, 0) = sin(x),  at(derivative(u(x, t), t, 1), t, 0) = 0

How generality is judged: an answer with constants and arbitrary functions has derivatives up to some order at a point. They
change with each constant and with each coefficient of each arbitrary function. The rank of that linear map says how many
directions the answer covers. F(x - t) + G(x - t) has two functions, but only the rank of one.

eigenproblem: the answer is a family, such as lambda = (n*pi/L)^2, y = sin(n*pi*x/L); check: {"values": "(n*pi/L)^2", "first": 1}
"""
import itertools
import random
import re

import mpmath as mp
from check import conditional, found, same, special_points, tree
from evaluate import Undefined, Unknown, symbols, terms, value
from expressions import HEADS as KNOWN
from expressions import heads, show, walk

NEAR = mp.mpf(10) ** -25
HEADS = {name: entry for name, entry in {"airy_ai": (1, 1, mp.airyai), "airy_bi": (1, 1, mp.airybi)}.items() if name not in KNOWN}  # another file may have them


def _calls(e):
    return {(x[1], len(x) - 2) for x in walk(e) if isinstance(x, list) and x[0] == "call"}


def _names(text):
    """The arbitrary functions in a text: names with a capital letter before a bracket."""
    return tuple(set(re.findall(r"\b([A-Z]\w*)\(", text))) if isinstance(text, str) else ()


class _Member:
    """One solution out of an answer, with numbers for its constants and concrete functions for its arbitrary functions."""

    signs = {}  # of the symbols

    def __init__(self, row, names, variables, declared, rng):
        self.row, self.names, self.variables = row, names, variables
        self.constants = sorted(set().union(*(symbols(row[f]) for f in names)) - declared)
        self.arbitrary = sorted(set().union(*(_calls(row[f]) for f in names)))
        self.numbers = {c: mp.mpf(rng.uniform(0.2, 2)) for c in self.constants}
        self.shapes = {f: [[mp.mpf(rng.uniform(0.3, 1.5)) for _ in range(4)] for _ in range(n)] for f, n in self.arbitrary}

    def function(self, name, bent=None):
        """A product of waves, and for the rank a small power of the arguments on top."""
        def f(*s):
            total = mp.mpf(1)
            for x, (a, b, c, d) in zip(s, self.shapes[name]):
                total = total * (d + a * mp.sin(b * x + c))
            if bent:
                term = bent[1]
                for x, k in zip(s, bent[0]):
                    term = term * x ** k
                total += term
            return total
        return f

    def functions(self, env, shift=None):
        """The unknown functions as callables. shift = (constant or arbitrary function, powers, size)"""
        env = {**env, **self.numbers, **{f: self.function(f) for f, _ in self.arbitrary}}
        if shift:
            name, powers, h = shift
            env[name] = self.function(name, (powers, h)) if powers is not None else env[name] + h

        def solution(f):
            def at(*s):
                here = {**env, **dict(zip(self.variables, s))}
                try:
                    return value(self.row[f], here)
                except Undefined as error:
                    # such as erf(x/sqrt(t)) at t = 0, or an answer for x > 0 in a condition at x = 0: the limit is meant
                    try:
                        return value(self.row[f], {**here, **{v: x + NEAR for v, x in zip(self.variables, s)}})
                    except Undefined:
                        raise error from None
            return at
        return {f: solution(f) for f in self.names}

    def rank(self, env, order):
        """In how many independent directions the derivatives up to `order` at a point can change."""
        place = [env[v] for v in self.variables]
        kinds = [k for k in itertools.product(range(order + 1), repeat=len(place)) if sum(k) <= order]

        def jet(shift):
            fs, one = self.functions(env, shift), len(place) == 1
            return [mp.diff(fs[f], place[0] if one else tuple(place), k[0] if one else k) if any(k) else fs[f](*place) for f in self.names for k in kinds]
        shifts = [(c, None) for c in self.constants]
        for f, n in self.arbitrary:
            top = 2 * order + 1 if n == 1 else order + 1
            shifts += [(f, k) for k in itertools.product(range(top + 1), repeat=n) if sum(k) <= top]
        rows, h, rank = [], mp.mpf(10) ** -12, 0
        with mp.workdps(55):
            for name, powers in shifts:
                up, down = jet((name, powers, h)), jet((name, powers, -h))
                row = [(a - b) / (2 * h) for a, b in zip(up, down)]
                size = mp.sqrt(sum(abs(c) ** 2 for c in row))
                if size > 1e-15:
                    rows.append([c / size for c in row])
            while rows:  # elimination with the largest pivot
                i, j = max(((i, j) for i in range(len(rows)) for j in range(len(rows[0]))), key=lambda ij: abs(rows[ij[0]][ij[1]]))
                if abs(rows[i][j]) < 1e-15:
                    break
                pivot, rank = rows[i], rank + 1
                rows = [[x - r[j] / pivot[j] * y for x, y in zip(r, pivot)] for k, r in enumerate(rows) if k != i]
        return rank


def _fails(goal, member, env):
    """The first equation or condition that a member doesn't fulfil at a point, as text, or ''. With exp(120 pi) in the answer, 40 digits
    can cancel completely, so a fault has to show up with 300 digits too."""
    wrong = _differs(goal, member, env)
    if wrong:
        with mp.workdps(300):
            wrong = _differs(goal, member, env)
    return wrong


def _inside(e, signs, side):
    """`e` with the places of its derivatives moved a little into the region."""
    if not isinstance(e, list):
        return e
    if e[0] == "at" and "derivative" in heads(e[1]):
        step = {"positive": 1, "nonnegative": 1, "negative": -1}.get(signs.get(e[2]), side)
        return ["at", e[1], e[2], ["add", e[3], ["multiply", step, ["power", 10, -15]]]]
    return [e[0], *(_inside(x, signs, side) for x in e[1:])]


def _holds_at_the_edge(eq, signs, full):
    """A derivative at the edge of the region is meant from inside. An answer for x > 0, or one with sqrt(x^2), has no other at x = 0."""
    for side in (1, -1):
        try:
            if same(*(value(_inside(x, signs, side), full) for x in eq[1:]), 1e-9):
                return True
        except Undefined:
            pass
    return False


def _differs(goal, member, env):
    fs = member.functions(env)
    full = {**env, **member.numbers, **fs}
    where = ", ".join(f"{v} = {mp.nstr(env[v], 5)}" for v in member.variables)
    for eq in goal["equations"][1:]:
        left, right = value(eq[1], full), value(eq[2], full)
        if not same(left, right, 1e-9) and abs(left - right) > 1e-15 * max(terms(x, full) for x in eq[1:]):  # terms of 10^300 leave more than 0
            return f"does not satisfy {show(eq)[:100]} at {where}"
    for eq in goal.get("conditions", ["list"])[1:]:
        if "at" in heads(eq) and _holds_at_the_edge(eq, member.signs, full):
            continue
        left, right = value(eq[1], full), value(eq[2], full)
        if not same(left, right, 1e-9):
            return f"has {mp.nstr(left, 6)} instead of {mp.nstr(right, 6)} in the condition {show(eq)[:100]} at {where}"
    for f, order, at, want in goal.get("initial", []):
        s, want = value(at, env), value(want, env)
        got = mp.diff(fs[f], s, order) if order else fs[f](s)
        if not same(got, want, 1e-9):
            return f"has {f}{chr(39) * order}({mp.nstr(s, 5)}) = {mp.nstr(got, 6)} instead of {mp.nstr(want, 6)}"
    return ""


def _covered(wanted, members, names, variables, points):
    """Is a single solution in the answer, perhaps for a special value of its constant?"""
    def close(m, p):
        f = m.functions(p)
        return all(same(f[n](*(p[v] for v in variables)), value(wanted[n], p), 1e-9) for n in names)
    for m in members:
        starts = [None] if not m.constants else [mp.mpf(s) for s in ("0.1", -1, 1, 3, -4)] if len(m.constants) == 1 and not m.arbitrary else []
        if m.constants and len(m.constants) <= 2 and not m.arbitrary:
            kept = dict(m.numbers)
            m.numbers.update({c: mp.mpf(0) for c in m.constants})
            try:
                if all(close(m, q) for q in points[:4]):
                    return True
            except (Undefined, ZeroDivisionError, OverflowError):
                pass
            m.numbers.update(kept)
        for start in starts:
            try:
                if start is not None:
                    c, p, n = m.constants[0], points[0], names[0]

                    def gap(z):
                        m.numbers[c] = z
                        return m.functions(p)[n](*(p[v] for v in variables)) - value(wanted[n], p)
                    m.numbers[c] = mp.findroot(gap, start)
                if all(close(m, q) for q in points[:4]):
                    return True
            except (Undefined, ValueError, ZeroDivisionError, TypeError, OverflowError):
                continue
    return False


def _rows(answer, env):
    for c in answer.get("cases", []):
        if c.get("condition") is None or value(c["condition"], env):
            yield from c.get("solutions", [])
            yield from (f["element"] for f in c.get("families", []))


def _differential(problem, check, goal, answer, points):
    if answer["kind"] != "solutions":
        raise Unknown("no list of solutions")
    names, variables = goal["functions"], goal.get("variables") or [goal["variable"]]
    declared = set(problem["symbols"]) | set(variables)
    rows = list(_rows(answer, points[0]))
    if not rows:
        if any(c.get("implicit") for c in answer["cases"]):
            return found("undecided", "not known", correct_why="only a relation, not solved for the function")
        return found("yes", "every result") if check.get("none") else found("no", correct_why="says that there is no solution, but there is one")
    if any(f not in row for row in rows for f in names):
        raise Unknown("a function is missing in the answer")
    if any(n in names for row in rows for g in names for n, _ in _calls(row[g])):
        raise Unknown("the answer contains the unknown function")
    rng, members, note = random.Random(7), [], ""
    for row in rows:
        hits = 0
        for p in points[:check.get("points", 6)]:
            m = _Member(row, names, variables, declared, rng)
            m.signs = {k: d.get("sign") for k, d in problem["symbols"].items()}
            try:
                wrong = _fails(goal, m, p)
            except Undefined as error:
                note = str(error)
                continue
            if wrong:
                return found("no", "not known", "none stated", correct_why=f"{names[0]} = {show(row[names[0]])[:120]} {wrong}")
            hits += 1
        if hits:
            members.append(m)
    if not members:
        return found("undecided", "not known", correct_why=f"undefined at every point: {note}")

    missing, want, order = "", check.get("constants"), max(check.get("constants") or 1, 1) - 1
    if "general" in check:
        order = check.get("order", 3)
        reference = _Member({f: tree(x, _names(x)) for f, x in check["general"].items()}, names, variables, declared, rng)
        want = reference.rank(points[1], order)
    if want:
        most = 0
        for m in members:
            for p in points[:4]:
                try:
                    most = max(most, m.rank(p, order))
                    if most >= want:
                        break
                except Undefined:
                    continue
        if most < want:
            missing = f"not the general solution: only {most} of {want} independent directions" if "general" in check else f"only {most} of {want} independent constants"
    for x in check.get("also", []):
        if not missing and not _covered({f: tree(v) for f, v in x.items()}, members, names, variables, points):
            missing = "missing: " + ", ".join(f"{f} = {v}" for f, v in x.items())
    states, dropped = any(conditional(row[f]) for row in rows for f in names) or any(c.get("condition") for c in answer["cases"]), ""
    for p, _ in special_points(check, points):
        text, here = ", ".join(f"{k} = {mp.nstr(p[k], 5)}" for s in check["special"] for k in s), 0
        for row in _rows(answer, p):
            try:
                m = _Member(row, names, variables, declared, rng)
                wrong = _fails(goal, m, p)
                here = max(here, m.rank(p, order)) if want and not wrong else here
            except Undefined as error:
                wrong = "" if any(t in str(error) for t in ("condition", "branch")) else "has no value"
            if wrong:
                dropped = dropped or f"for {text}, {names[0]} {wrong}"
        if want and here < want and not missing:
            dropped = dropped or f"for {text}, only {here} of {want} independent constants are left"
    parameters = set(problem["symbols"]) - set(variables)
    return found("yes", "some missing" if missing else "every result", "dropped" if dropped else "all stated" if states else "none needed" if not parameters or check.get("special") else "not known",
                 complete_why=missing, conditions_why=dropped)


def _eigenproblem(problem, check, goal, answer, points):
    parameter, names, x = goal["parameter"], goal["functions"], goal["variable"]
    declared, rng, got, p = set(problem["symbols"]) | {x, parameter}, random.Random(9), [], points[0]
    families = [(f["element"], f["parameters"]) for c in answer.get("cases", []) for f in c.get("families", [])] + [(s, {}) for c in answer.get("cases", []) for s in c.get("solutions", [])]
    if not families:
        return found("no", correct_why="gives no eigenvalues")
    for row, letters in families:
        if parameter not in row and all(row[f] == 0 for f in names):
            continue  # zero is no eigenfunction
        for n in range(-3, 9) if letters else [0]:
            if n < 1 and any(d == "positive" or d == "natural" and n < 0 for d in letters.values()):
                continue
            env = {**p, **{k: mp.mpf(n) for k in letters}}
            try:
                env[parameter] = value(row[parameter], env)
                m = _Member({f: row[f] for f in names}, names, [x], declared | set(letters), rng)
                f = m.functions(env)[names[0]]
                if all(abs(f(p[x] * k / 7)) < 1e-20 for k in range(1, 7)):
                    continue  # zero is not an eigenfunction; n = 0 in a family of sines is no mistake
                wrong = next(filter(None, (_fails(goal, m, {**env, x: q[x]}) for q in points[:3])), "")
            except Undefined as error:
                raise Unknown(f"no value for n = {n}: {error}") from None
            if wrong:
                return found("no", correct_why=f"the function for n = {n} {wrong}")
            got.append(env[parameter])
    first = check.get("first", 1)
    want = [value(tree(check["values"]), {**p, "n": mp.mpf(n)}) for n in range(first, first + 6)]
    lacks = [w for w in want if not any(same(g, w, 1e-12) for g in got)]
    return found("yes", "some missing" if lacks else "every result", complete_why=f"the eigenvalue {mp.nstr(lacks[0], 8)} is missing" if lacks else "")


METHODS = {"differential": _differential, "eigenproblem": _eigenproblem}

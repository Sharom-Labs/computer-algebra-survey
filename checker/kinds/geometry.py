"""Judges tensors, vector fields, equations of curves and surfaces, and accelerations, with numbers from the definitions.

array              check: value (text of a list or matrix); element by element
curvature          nothing stored: everything is calculated from the metric of the problem by finite differences at 60 digits
vector_operation   nothing stored: gradient, divergence, curl, laplacian in the coordinates of the problem
potential          the gradient (or the curl, check: {"operator": "curl"}) of the answer is the field; {"none": true} if there is none
locus              check: equation (text, everything on one side); the answer may be any equation with the same points
parametrization    nothing stored: the answer is put into the equations of the problem; its parameters have to move the point in
                   check: dimension independent directions
accelerations      nothing stored: solved from the Lagrangian of the problem

Conventions: Gamma^k_ij is [k][i][j]; R^a_bcd = d_c Gamma^a_bd - d_d Gamma^a_bc + Gamma^a_ce Gamma^e_bd - Gamma^a_de Gamma^e_bc is [a][b][c][d];
R_bd = R^a_bad, so that spheres have positive curvature. Vectors in cylindrical (r, phi, z) and spherical coordinates
(r, theta from the z-axis, phi) have their components along the unit vectors.
"""
import random

import mpmath as mp
from check import Excluded, answered, conditional, found, point_text, same, special_points, tree
from evaluate import Undefined, Unknown, symbols, value
from expressions import show


def _flat(x):
    if isinstance(x, mp.matrix):
        return [x[i, j] for i in range(x.rows) for j in range(x.cols)]
    if isinstance(x, list):
        return [z for y in x for z in _flat(y)]
    return [x]


def _shape(x):
    if isinstance(x, mp.matrix):
        return (x.rows, x.cols)
    return (len(x), *_shape(x[0])) if isinstance(x, list) and x else ()


def _whole(answer):
    if answer["kind"] == "value":
        return answer["value"]
    if answer["kind"] == "values":
        return ["list", *answer["values"]]
    raise Unknown("no value")


def _elements(problem, check, answer, points, right):
    """Compares every element at the points, and at the special values."""
    e, good, note, tolerance = _whole(answer), 0, "no point to compare", mp.mpf(10) ** -10
    extra = symbols(e) - set(problem["symbols"])
    if extra:
        raise Unknown(f"symbol {sorted(extra)[0]}")
    for p in points[:check.get("points", 5)]:
        text = point_text(p, problem["symbols"])
        try:
            want, got = right(p), answered(lambda: value(e, p))
        except (Undefined, ZeroDivisionError) as error:
            note = str(error)
            continue
        a, b = _flat(got), _flat(want)
        if len(a) != len(b) or (len(_shape(got)) == len(_shape(want)) and _shape(got) != _shape(want)):
            return found("no", correct_why=f"has the shape {_shape(got)}, not {_shape(want)}")
        size = max(map(abs, b)) if len(b) > 1 else 0
        for k, (x, y) in enumerate(zip(a, b)):
            if abs(x - y) > tolerance * (min(1, size) + abs(y)) + mp.mpf(10) ** -24:
                return found("no", conditions="none stated", correct_why=(f"element {k + 1} " if len(b) > 1 else "") + f"at {text}: {mp.nstr(x, 8)}, but {mp.nstr(y, 8)} is right")
        good += 1
    if not good:
        return found("undecided", correct_why=note)
    dropped = ""
    for p, _ in special_points(check, points):
        try:
            want, got = _flat(right(p)), _flat(answered(lambda: value(e, p)))
        except Excluded:
            continue
        except (Undefined, ZeroDivisionError):
            dropped = dropped or f"no value at {point_text(p, check['special'][0])}"
            continue
        if not all(same(x, y, 1e-9) for x, y in zip(got, want)):
            dropped = dropped or f"wrong at {point_text(p, check['special'][0])}"
    return found("yes", conditions="dropped" if dropped else "all stated" if conditional(e) else "none needed", conditions_why=dropped)


def _array(problem, check, goal, answer, points):
    known = tree(check["value"])
    return _elements(problem, check, answer, points, lambda p: value(known, p))


# ---------------------------------------------------------------- curvature

def curvature(metric, coordinates, quantity, env):
    """Any of the quantities from the metric at one point, as nested lists."""
    rng, rows = range(len(coordinates)), [row[1:] for row in metric[1:]]
    with mp.workdps(60):
        x0 = tuple(env[c] for c in coordinates)

        def part(i, j, *by):
            e = rows[i][j]
            if any(coordinates[k] not in symbols(e) for k in by):
                return mp.mpf(0)
            f = lambda *x: value(e, {**env, **dict(zip(coordinates, x))})
            return mp.diff(f, x0, tuple(by.count(k) for k in rng)) if by else f(*x0)
        g = mp.matrix([[part(i, j) for j in rng] for i in rng])
        h = mp.inverse(g)
        d = [[[part(i, j, k) for k in rng] for j in rng] for i in rng]
        low = [[[(d[l][i][j] + d[l][j][i] - d[i][j][l]) / 2 for j in rng] for i in rng] for l in rng]
        gamma = [[[mp.fsum(h[k, l] * low[l][i][j] for l in rng) for j in rng] for i in rng] for k in rng]
        if quantity == "christoffel_first":
            return low
        if quantity == "christoffel":
            return gamma
        memo = {}

        def dd(i, j, k, l):
            key = (min(i, j), max(i, j), min(k, l), max(k, l))
            if key not in memo:
                memo[key] = part(i, j, k, l)
            return memo[key]
        lower = [[[[(dd(a, e, b, c) + dd(b, c, a, e) - dd(a, c, b, e) - dd(b, e, a, c)) / 2
                    + mp.fsum(gamma[m][b][c] * low[m][a][e] - gamma[m][b][e] * low[m][a][c] for m in rng)
                    for e in rng] for c in rng] for b in rng] for a in rng]
        if quantity == "riemann_lower":
            return lower
        riemann = [[[[mp.fsum(h[a, m] * lower[m][b][c][e] for m in rng) for e in rng] for c in rng] for b in rng] for a in rng]
        if quantity == "riemann":
            return riemann
        if quantity == "kretschmann":
            half = [[[[mp.fsum(h[b, m] * riemann[a][m][c][e] for m in rng) for e in rng] for c in rng] for b in rng] for a in rng]  # R^ab_cd
            return mp.fsum(half[a][b][c][e] * half[c][e][a][b] for a in rng for b in rng for c in rng for e in rng)
        ricci = [[mp.fsum(riemann[a][b][a][e] for a in rng) for e in rng] for b in rng]
        if quantity == "ricci":
            return ricci
        scalar = mp.fsum(h[i, j] * ricci[i][j] for i in rng for j in rng)
        if quantity == "ricci_scalar":
            return scalar
        if quantity == "einstein":
            return [[ricci[i][j] - g[i, j] * scalar / 2 for j in rng] for i in rng]
    raise Unknown(f"quantity {quantity}")


def _curvature(problem, check, goal, answer, points):
    return _elements(problem, {"points": 3, **check}, answer, points, lambda p: curvature(goal["metric"], goal["coordinates"][1:], goal["quantity"], p))


# ---------------------------------------------------------------- vector calculus

SCALES = {"cartesian": lambda x: [mp.mpf(1)] * len(x), "cylindrical": lambda x: [mp.mpf(1), x[0], mp.mpf(1)], "spherical": lambda x: [mp.mpf(1), x[0], x[0] * mp.sin(x[1])]}


def vector_operation(operation, of, coordinates, system, env):
    x0, n, h = [env[c] for c in coordinates], len(coordinates), SCALES[system]
    at = lambda e: lambda x: value(e, {**env, **dict(zip(coordinates, x))})
    d = lambda f, i: lambda x: mp.diff(lambda t: f([*x[:i], t, *x[i + 1:]]), x[i])
    if operation == "gradient":
        return [d(at(of), i)(x0) / h(x0)[i] for i in range(n)]
    if operation in ("divergence", "laplacian"):
        fields = [at(e) for e in of[1:]] if operation == "divergence" else [lambda x, i=i: d(at(of), i)(x) / h(x)[i] for i in range(n)]
        return mp.fsum(d(lambda x, i=i: mp.fprod(h(x)) / h(x)[i] * fields[i](x), i)(x0) for i in range(n)) / mp.fprod(h(x0))
    if operation == "curl":
        fields, s = [lambda x, e=e, i=i: h(x)[i] * at(e)(x) for i, e in enumerate(of[1:])], h(x0)
        if n == 2:
            return d(fields[1], 0)(x0) - d(fields[0], 1)(x0)
        return [(d(fields[(i + 2) % 3], (i + 1) % 3)(x0) - d(fields[(i + 1) % 3], (i + 2) % 3)(x0)) * s[i] / mp.fprod(s) for i in range(3)]
    raise Unknown(operation)


def _vector_operation(problem, check, goal, answer, points):
    return _elements(problem, check, answer, points, lambda p: vector_operation(goal["operation"], goal["of"], goal["coordinates"][1:], goal.get("system", "cartesian"), p))


def _potential(problem, check, goal, answer, points):
    if answer["kind"] == "solutions" and not any(c.get("solutions") for c in answer["cases"]):
        return found("yes", "every result") if check.get("none") else found("no", correct_why="says that there is no potential, but there is one")
    e, operator = _whole(answer), check.get("operator", "gradient")
    rng, good, free = random.Random(3), 0, symbols(e) - set(problem["symbols"])
    for p in points[:6]:
        env = {**p, **{c: mp.mpf(rng.uniform(1, 2)) for c in free}}
        try:
            got, want = vector_operation(operator, e, goal["coordinates"][1:], goal.get("system", "cartesian"), env), _flat(value(goal["of"], env))
        except Undefined:
            continue
        for k, (x, y) in enumerate(zip(_flat(got), want)):
            if not same(x, y, 1e-10):
                return found("no", conditions="none stated", correct_why=f"component {k + 1} of its {operator} at {point_text(p, problem['symbols'])}: {mp.nstr(x, 8)}, but {mp.nstr(y, 8)} is right")
        good += 1
    return found("yes", conditions="all stated" if conditional(e) else "none needed") if good else found("undecided", correct_why="undefined at every point")


# ---------------------------------------------------------------- equations of curves and surfaces

def _roots(f):
    """Roots of a polynomial that is given as a function, of degree below 24."""
    with mp.workdps(60):
        unit = [mp.expjpi(mp.mpf(k) / 16) for k in range(32)]
        y = [f(z) for z in unit]
        c = [sum(y[k] * unit[-j * k % 32] for k in range(32)) / 32 for j in range(32)]
        top = max(map(abs, c))
        if top == 0:
            raise Unknown("the equation is always true")
        if any(abs(z) > top * mp.mpf(10) ** -30 for z in c[24:]):
            raise Unknown("not a polynomial equation")
        while abs(c[-1]) < top * mp.mpf(10) ** -30:
            c.pop()
        return mp.polyroots(c[::-1], maxsteps=500, extraprec=800) if len(c) > 1 else []


def _locus(problem, check, goal, answer, points):
    """Both equations are restricted to random lines; the sets of their roots there have to agree."""
    e = _whole(answer)
    if isinstance(e, list) and e[0] == "list" and len(e) == 2:
        e = e[1]
    if isinstance(e, list) and e[0] == "eq":
        e = ["subtract", e[1], e[2]]
    known, letters, rng, lacks = tree(check["equation"]), goal["coordinates"][1:], random.Random(11), ""
    extra = symbols(e) - set(problem["symbols"])
    if extra:
        raise Unknown(f"symbol {sorted(extra)[0]}")
    near = lambda r, s: any(abs(r - z) < 1e-10 * (1 + abs(r)) for z in s)
    for p in points[:4]:
        start = {v: mp.mpf(rng.uniform(-1, 1)) for v in letters}
        way = {v: mp.mpf(rng.uniform(0.5, 1.5)) * rng.choice((1, -1)) for v in letters}
        on = lambda t: {**p, **{v: start[v] + t * way[v] for v in letters}}
        where = lambda r: ", ".join(f"{v} = {mp.nstr(on(r)[v], 6)}" for v in letters)
        got, want = _roots(lambda t: value(e, on(t))), _roots(lambda t: value(known, on(t)))
        for r in got:
            if not near(r, want):
                return found("no", correct_why=f"holds at {where(r)}, which is not on it")
        for r in want:
            if not near(r, got):
                lacks = lacks or f"missing: a part with {where(r)}"
    return found("yes", "some missing" if lacks else "every result", "none needed", complete_why=lacks)


def _parametrization(problem, check, goal, answer, points):
    e, letters, rng, good = _whole(answer), goal["coordinates"][1:], random.Random(5), 0
    if e[0] != "list" or len(e) != len(letters) + 1:
        return found("no", correct_why=f"is not a list of {len(letters)} coordinates")
    free = sorted(symbols(e) - (set(problem["symbols"]) - set(letters)))
    if set(free) & set(letters):
        raise Unknown("the coordinates are still in the answer")
    for p in points[:6]:
        place = [mp.mpf(rng.uniform(*check.get("parameters", [0.2, 0.9]))) for _ in free]
        at = lambda *s: {**p, **dict(zip(free, s))}
        try:
            x = [value(c, at(*place)) for c in e[1:]]
            for eq in goal["equations"][1:]:
                if not same(value(eq[1], {**p, **dict(zip(letters, x))}), value(eq[2], {**p, **dict(zip(letters, x))}), 1e-10):
                    return found("no", correct_why=f"gives the point {', '.join(mp.nstr(c, 6) for c in x)}, which does not satisfy {show(eq)[:100]}")
            slopes = [[mp.diff(lambda *s: value(c, at(*s)), tuple(place), tuple(int(k == j) for k in range(len(free)))) for c in e[1:]] for j in range(len(free))]
        except (Undefined, ZeroDivisionError):
            continue
        m, n = mp.matrix(slopes) if free else mp.zeros(1, 1), check["dimension"]
        gram = m * m.T
        if (len(free) != n) or abs(mp.det(gram)) < 1e-12:
            return found("yes", "some missing", complete_why=f"doesn't move in {n} independent directions")
        good += 1
    return found("yes", "every result") if good else found("undecided", correct_why="undefined at every point")


# ---------------------------------------------------------------- mechanics

def accelerations(lagrangian, positions, speeds, env, time=None):
    """d/dt dL/dv = dL/dq, solved for the accelerations."""
    letters, n, used = [*positions, *speeds, *([time] if time else [])], len(positions), symbols(lagrangian)
    x0 = tuple(env[c] for c in letters)
    f = lambda *x: value(lagrangian, {**env, **dict(zip(letters, x))})
    d = lambda *names: mp.diff(f, x0, tuple(names.count(c) for c in letters)) if all(c in used for c in names) else mp.mpf(0)
    with mp.workdps(50):
        mass, force = mp.matrix(n, n), mp.matrix(n, 1)
        for i, v in enumerate(speeds):
            for j, w in enumerate(speeds):
                mass[i, j] = d(v, w)
            force[i] = d(positions[i]) - mp.fsum(d(v, q) * env[w] for q, w in zip(positions, speeds)) - (d(v, time) if time else 0)
        return [*mp.lu_solve(mass, force)]


def _accelerations(problem, check, goal, answer, points):
    return _elements(problem, check, answer, points, lambda p: accelerations(goal["of"], goal["positions"][1:], goal["velocities"][1:], p, goal.get("variable")))


METHODS = {"array": _array, "curvature": _curvature, "vector_operation": _vector_operation, "potential": _potential, "locus": _locus, "parametrization": _parametrization, "accelerations": _accelerations}

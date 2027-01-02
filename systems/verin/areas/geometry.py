"""Geometry, vector calculus, and mechanics with Verin.

Commands of Verin: gradient, divergence, curl, and laplacian with a coordinate system, potential, and line_integral along a Curve.
The rest is written out from the definition.
"""
import verin as V

import area_files


def listed(system, x):
    """Nested lists of simplified elements"""
    def read(v):
        if isinstance(v, (list, tuple)):
            return ["list", *map(read, v)]
        return system.value(v.simplify() if hasattr(v, "simplify") else v)[1]["value"]
    return x, {"kind": "value", "value": read(x)}


def simple(x):
    return x.simplify() if hasattr(x, "simplify") else x


def build(system, step, results, *names):
    return [system.build(step[n], results) for n in names]


def total(terms):
    terms = list(terms)
    r = terms[0]
    for x in terms[1:]:
        r = r + x
    return r


def dot(a, b):
    return total(x * y for x, y in zip(a, b))


def cross(a, b):
    return [a[(i + 1) % 3] * b[(i + 2) % 3] - a[(i + 2) % 3] * b[(i + 1) % 3] for i in range(3)]


def D(f, *by):
    f = f if hasattr(f, "derivative") else V.Integer(f)
    for x in by:
        f = f.derivative(x)
    return f


def number(x):
    return x if hasattr(x, "derivative") else V.Integer(x)


# ---------------------------------------------------------------- metrics

def curvature(system, step, results):
    g, x = build(system, step, results, "metric", "coordinates")
    quantity, n = step["quantity"], range(len(x))
    low = [[[(D(g[k][i], x[j]) + D(g[k][j], x[i]) - D(g[i][j], x[k])) / 2 for j in n] for i in n] for k in n]
    if quantity == "christoffel_first":
        return listed(system, low)
    inverse = V.Matrix(g).inverse()
    up = [[simple(inverse.entry(i, j)) for j in n] for i in n]
    gamma = [[[simple(total(up[k][m] * low[m][i][j] for m in n)) for j in n] for i in n] for k in n]
    if quantity == "christoffel":
        return listed(system, gamma)
    riemann = [[[[simple(D(gamma[a][b][d], x[c]) - D(gamma[a][b][c], x[d]) + total(gamma[a][c][e] * gamma[e][b][d] - gamma[a][d][e] * gamma[e][b][c] for e in n))
                  for d in n] for c in n] for b in n] for a in n]
    if quantity == "riemann":
        return listed(system, riemann)
    if quantity == "kretschmann":
        half = [[[[simple(total(up[b][m] * riemann[a][m][c][d] for m in n)) for d in n] for c in n] for b in n] for a in n]
        return system.value(simple(total(half[a][b][c][d] * half[c][d][a][b] for a in n for b in n for c in n for d in n)))
    ricci = [[simple(total(riemann[a][b][a][d] for a in n)) for d in n] for b in n]
    if quantity == "ricci":
        return listed(system, ricci)
    scalar = simple(total(up[i][j] * ricci[i][j] for i in n for j in n))
    return system.value(scalar) if quantity == "ricci_scalar" else listed(system, [[ricci[i][j] - g[i][j] * scalar / 2 for j in n] for i in n])


def induced_metric(system, step, results):
    r, g, x = build(system, step, results, "surface", "metric", "coordinates")
    n = range(len(r))
    return listed(system, [[total(D(r[i], a) * g[i][j] * D(r[j], b) for i in n for j in n) for b in x] for a in x])


def lie_bracket(system, step, results):
    (f, g), x = build(system, step, results, "of", "coordinates")
    return listed(system, [total(a * D(v, y) - b * D(u, y) for a, b, y in zip(f, g, x)) for u, v in zip(f, g)])


# ---------------------------------------------------------------- vector calculus

def chart(system, step):
    """The letters of the problem become the axes of a coordinate system of Verin."""
    letters, kind = step["coordinates"][1:], step.get("system", "cartesian")
    names = [system.letter + "c" + "xyz"[k] for k in range(len(letters))]
    axes = {"cartesian": lambda: V.Coordinates.cartesian(*names), "cylindrical": lambda: V.Coordinates.cylindrical(radius=names[0], azimuth=names[1]),
            "spherical": lambda: V.Coordinates.spherical(radius=names[0], polar=names[1], azimuth=names[2])}[kind]()
    for name, axis in zip(letters, axes):
        system.symbols[name] = axis
        system.back[str(axis)] = name
    return axes


def operator(system, step, results):
    axes, name = chart(system, step), step["operation"]
    (of,) = build(system, step, results, "of")
    r = getattr(V.Vector(axes, tuple(of)) if name in ("divergence", "curl") else of, name)(axes)
    return listed(system, r.components()) if name == "gradient" or name == "curl" and len(step["coordinates"]) == 4 else system.value(simple(r))


def potential(system, step, results):
    axes = chart(system, step)
    field = V.Vector(axes, tuple(build(system, step, results, "of")[0]))
    if field.is_conservative() is False:
        return None, {"kind": "solutions", "cases": [{"solutions": [], "complete": True}]}
    try:
        return system.value(field.potential())
    except V.InvalidArgument as error:
        return None, {"kind": "none", "why": f"can't decide: {error}"}


def line_integral(system, step, results):
    t, curve, low, high = build(system, step, results, "variable", "curve", "from", "to")
    axes = chart(system, step)
    field = V.Vector(axes, tuple(build(system, step, results, "of")[0]))
    return system.value(field.line_integral(along=V.Curve.parametric(t, tuple(curve), over=(low, high))))


def arc_length(system, step, results):
    t, curve, low, high = build(system, step, results, "variable", "curve", "from", "to")
    return system.value(V.sqrt(simple(total(D(c, t) ** 2 for c in curve))).integrate(t, over=(low, high)))


def surface_integral(system, step, results):
    r, ranges = build(system, step, results, "surface", "ranges")
    normal = cross([D(c, ranges[0][0]) for c in r], [D(c, ranges[1][0]) for c in r])
    if "of" in step:
        of, letters = build(system, step, results, "of", "coordinates")
        place = dict(zip(letters, map(number, r)))
        inside = simple(dot([number(c).substitute(place) for c in of], normal))
    else:
        inside = V.sqrt(simple(dot(normal, normal)))
    for x, low, high in ranges:
        inside = inside.integrate(x, over=(low, high))
    return system.value(inside)


# ---------------------------------------------------------------- curves and surfaces

def curve(system, step, results):
    (r, t), name = build(system, step, results, "curve", "variable"), step["operation"]
    r = [*map(number, r), *([V.Integer(0)] if len(r) == 2 else [])]
    derive = lambda v: [D(c, t) for c in v]
    length = lambda v: V.sqrt(simple(dot(v, v)))
    a = derive(r)
    b = derive(a)
    if name == "curve_curvature":
        return system.value(simple(length(cross(a, b)) / length(a) ** 3))
    if name == "curve_torsion":
        return system.value(simple(dot(cross(a, b), derive(b)) / dot(cross(a, b), cross(a, b))))
    tangent = [simple(c / length(a)) for c in a]
    turn = derive(tangent)
    normal = [simple(c / length(turn)) for c in turn]
    return listed(system, [tangent, normal, cross(tangent, normal)])


def surface_curvature(system, step, results):
    r, (u, v) = build(system, step, results, "surface", "coordinates")
    a, b = [D(c, u) for c in r], [D(c, v) for c in r]
    n = cross(a, b)
    size = V.sqrt(simple(dot(n, n)))
    n = [c / size for c in n]
    E, F, G = (simple(dot(*w)) for w in ((a, a), (a, b), (b, b)))
    L, M, N = (simple(dot([D(c, *w) for c in r], n)) for w in ((u, u), (u, v), (v, v)))
    area = E * G - F**2
    return system.value(simple((L * N - M**2) / area if step["operation"] == "gaussian_curvature" else (E * N - 2 * F * M + G * L) / (2 * area)))


def flat(system, tree, results):
    return system.build(["subtract", *tree[1:]] if tree[0] == "eq" else tree, results)


def eliminate(system, equations, parameter, letters):
    """One equation in the letters. sin and cos become two letters with s^2 + c^2 = 1."""
    s, c = (V.Symbol(system.letter + n, domain=V.Reals) for n in ("sn", "cs"))
    sine, cosine = V.sin(parameter), V.cos(parameter)
    polynomials = [e.substitute_exact({sine: s, cosine: c}) for e in equations]
    if any(x in p.free_symbols() for p in polynomials for x in (s, c)):
        polynomials.append(s**2 + c**2 - 1)
    gone = [x for x in (parameter, s, c) if any(x in p.free_symbols() for p in polynomials)]
    product = V.Integer(1)
    for p in V.groebner_basis(polynomials, [*gone, *letters]):
        if not any(x in p.free_symbols() for x in gone):
            product = product * p
    return product.equal_to(0)


def envelope(system, step, results):
    of, t, letters = build(system, step, results, "of", "variable", "coordinates")
    return system.value(eliminate(system, [of, D(of, t)], t, letters))


def implicitize(system, step, results):
    of, letters = build(system, step, results, "of", "coordinates")
    (t,) = {str(x): x for e in of for x in e.free_symbols()}.values()
    return system.value(eliminate(system, [x - e for x, e in zip(letters, of)], t, letters))


def plane_of_curve(system, step, results):
    """The combination of two equations in which the terms of degree two cancel"""
    letters = build(system, step, results, "coordinates")[0]
    a, b = (flat(system, e, results) for e in step["equations"][1:])
    for i, x in enumerate(letters):
        for y in letters[i:]:
            k, m = (simple(D(f, x, y)) for f in (a, b))
            if str(k) != "0":
                plane = (m * a - k * b).expand()
                if all(str(simple(D(plane, u, v))) == "0" for u in letters for v in letters):
                    return system.value(plane.equal_to(0))
    raise NotImplementedError("no plane by a combination of the equations")


def tangent(system, step, results):
    """The first term that isn't 0 when the curve is enlarged around the point"""
    f = flat(system, step["of"], results)
    letters, place = build(system, step, results, "coordinates", "at")
    h = V.Symbol(system.letter + "hh", domain=V.Reals)
    near = f.substitute({x: p + h * (x - p) for x, p in zip(letters, place)})
    for k in range(7):
        term = simple((near.derivative(h, k) if k else near).substitute({h: V.Integer(0)}))
        if str(term).split("  (")[0] != "0":
            return system.value(term.equal_to(0))
    raise NotImplementedError("no term up to the sixth order")


def tangent_from(system, step, results):
    f = flat(system, step["of"], results)
    letters, through = build(system, step, results, "coordinates", "through")
    slope = [D(f, x) for x in letters]
    places = (f.equal_to(0) & dot(slope, [q - x for q, x in zip(through, letters)]).equal_to(0)).solve(*letters)
    if places.solution_is_finite() is not True:
        return None, {"kind": "none", "why": f"unsolved: {places}"[:300]}
    product = V.Integer(1)
    for values in places.solution_values():
        product = product * dot([d.substitute(dict(zip(letters, values))) for d in slope], [x - q for q, x in zip(through, letters)])
    return system.value(product.equal_to(0))


# ---------------------------------------------------------------- mechanics

def accelerations(system, step, results):
    L, q, v = build(system, step, results, "of", "positions", "velocities")
    time = system.symbols[step["variable"]] if "variable" in step else None
    mass = V.Matrix([[simple(D(L, a, b)) for b in v] for a in v])
    force = [simple(D(L, x) - total(D(L, a, y) * b for y, b in zip(q, v)) - (D(L, a, time) if time is not None else 0)) for x, a in zip(q, v)]
    found = mass.linear_solve(V.Matrix([[f] for f in force]))
    return listed(system, [found.entry(k, 0) for k in range(len(q))])


def hamiltonian(system, step, results):
    L, v, p = build(system, step, results, "of", "velocities", "momenta")
    found = system.conjunction([D(L, a).equal_to(b) for a, b in zip(v, p)]).solve(*v)
    if found.solution_is_finite() is not True:
        return None, {"kind": "none", "why": f"unsolved: {found}"[:300]}
    place = dict(zip(v, found.solution_values()[-1]))
    return system.value(simple((dot(v, p) - L).substitute(place)))


def poisson_bracket(system, step, results):
    (a, b), q, p = build(system, step, results, "of", "positions", "momenta")
    return system.value(simple(total(D(a, x) * D(b, y) - D(a, y) * D(b, x) for x, y in zip(q, p))))


def compute(system, step, results):
    """Each element of a list by itself: Verin has no lists of its own."""
    if step["of"][0] != "list":
        return None
    values = [system.value(system.build(e, results)) for e in step["of"][1:]]
    return [x for x, _ in values], {"kind": "value", "value": ["list", *(a["value"] for _, a in values)]}


def absent(what, where):
    """An operation that Verin doesn't have: we looked through the reference pages of its operations."""
    def refuse(system, step, results):
        raise area_files.NotOffered(what, where)
    return refuse


OPERATIONS = {"vector_potential": absent("the vector potential of a field: potential() finds scalar potentials only", "docs/reference/operations/calculus.md"),
              "parametrize": absent("rational parametrizations of curves and surfaces", "docs/reference/operations"),
              "argmax": absent("the place of a maximum: maximum() is for the elements of a sequence", "docs/reference/operations/linear_algebra.md"),
              "compute": compute, "curvature": curvature, "induced_metric": induced_metric, "lie_bracket": lie_bracket, "gradient": operator, "divergence": operator, "curl": operator,
              "laplacian": operator, "potential": potential, "line_integral": line_integral, "arc_length": arc_length, "surface_integral": surface_integral,
              "surface_area": surface_integral, "curve_curvature": curve, "curve_torsion": curve, "frenet_frame": curve, "gaussian_curvature": surface_curvature,
              "mean_curvature": surface_curvature, "envelope": envelope, "implicitize": implicitize, "plane_of_curve": plane_of_curve, "tangent": tangent,
              "tangent_from": tangent_from, "accelerations": accelerations, "hamiltonian": hamiltonian, "poisson_bracket": poisson_bracket}

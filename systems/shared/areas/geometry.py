"""Geometry, vector calculus, and mechanics with SymPy's interface.

Commands of SymPy: metric_to_Christoffel_2nd, metric_to_Riemann_components, and metric_to_Ricci_components of sympy.diffgeom;
CoordSys3D, gradient, divergence, curl, scalar_potential, vector_integrate, and ImplicitRegion of sympy.vector; LagrangesMethod of
sympy.physics.mechanics; maximum of sympy.calculus. The rest is written out from the definition.
"""
import sympy as S

import area_files


def listed(system, x):
    """Nested lists of simplified elements"""
    tidy = lambda v: [tidy(u) for u in v] if isinstance(v, (list, tuple)) else S.simplify(v)
    x = tidy(x)
    return system.value(x)


def field(name):
    """A value from a step: field('of')(system, step, results)"""
    return lambda system, step, results: system.build(step[name], results)


OF, COORDINATES, SURFACE, CURVE = field("of"), field("coordinates"), field("surface"), field("curve")


# ---------------------------------------------------------------- metrics

def curvature(system, step, results):
    from sympy.diffgeom import CoordSystem, Manifold, Patch, TensorProduct, metric_to_Christoffel_1st, metric_to_Christoffel_2nd, metric_to_Ricci_components, metric_to_Riemann_components
    letters, rows, quantity = COORDINATES(system, step, results), system.build(step["metric"], results), step["quantity"]
    n = len(letters)
    chart = CoordSystem("chart", Patch("patch", Manifold("space", n)), letters)
    there = dict(zip(letters, chart.coord_functions()))
    back = {v: k for k, v in there.items()}
    d = chart.base_oneforms()
    metric = sum(S.sympify(rows[i][j]).subs(there, simultaneous=True) * TensorProduct(d[i], d[j]) for i in range(n) for j in range(n))
    nested = lambda a: [nested(x) for x in a] if hasattr(a, "__len__") else S.simplify(S.sympify(a).subs(back))
    if quantity in ("christoffel", "christoffel_first", "riemann", "ricci"):
        command = {"christoffel": metric_to_Christoffel_2nd, "christoffel_first": metric_to_Christoffel_1st, "riemann": metric_to_Riemann_components, "ricci": metric_to_Ricci_components}[quantity]
        return system.value(nested(command(metric).tolist()))
    g = S.Matrix(rows)
    up = g.inv().applyfunc(S.simplify)
    if quantity == "kretschmann":
        r = nested(metric_to_Riemann_components(metric).tolist())
        each = range(n)
        half = [[[[S.simplify(sum(up[b, m] * r[a][m][c][e] for m in each)) for e in each] for c in each] for b in each] for a in each]
        return system.value(S.simplify(sum(half[a][b][c][e] * half[c][e][a][b] for a in each for b in each for c in each for e in each)))
    ricci = S.Matrix(nested(metric_to_Ricci_components(metric).tolist()))
    scalar = S.simplify((up * ricci).trace())
    return system.value(scalar) if quantity == "ricci_scalar" else listed(system, (ricci - g * scalar / 2).tolist())


def induced_metric(system, step, results):
    j = S.Matrix(SURFACE(system, step, results)).jacobian(COORDINATES(system, step, results))
    return listed(system, (j.T * S.Matrix(system.build(step["metric"], results)) * j).tolist())


def lie_bracket(system, step, results):
    (f, g), x = (S.Matrix(v) for v in OF(system, step, results)), COORDINATES(system, step, results)
    return listed(system, list(g.jacobian(x) * f - f.jacobian(x) * g))


# ---------------------------------------------------------------- vector calculus

def space(step, letters):
    """(SymPy's coordinate system, its letters for ours, and back)"""
    from sympy.vector import CoordSys3D
    kind = step.get("system", "cartesian")
    chart = CoordSys3D("chart") if kind == "cartesian" else CoordSys3D("chart", transformation=kind, variable_names=["q1", "q2", "q3"])
    there = dict(zip(letters, chart.base_scalars()))
    return chart, there, {v: k for k, v in there.items()}


def vector(chart, components):
    return sum((c * e for c, e in zip(components, chart.base_vectors())), S.Integer(0) * chart.base_vectors()[0])


def operator(system, step, results):
    from sympy.vector import curl, divergence, gradient
    letters, of, name = COORDINATES(system, step, results), OF(system, step, results), step["operation"]
    chart, there, back = space(step, letters)
    put = lambda e: S.sympify(e).subs(there, simultaneous=True)
    if name in ("gradient", "laplacian"):
        r = gradient(put(of))
        if name == "laplacian":
            return system.value(S.simplify(divergence(r).subs(back)))
        return listed(system, [c.subs(back) for c in r.to_matrix(chart)][:len(letters)])
    f = vector(chart, map(put, of))
    if name == "divergence":
        return system.value(S.simplify(divergence(f).subs(back)))
    parts = [c.subs(back) for c in curl(f).to_matrix(chart)]
    return listed(system, parts if len(letters) == 3 else parts[2])


def potential(system, step, results):
    from sympy.vector import is_conservative, scalar_potential
    chart, there, back = space(step, COORDINATES(system, step, results))
    f = vector(chart, [S.sympify(e).subs(there, simultaneous=True) for e in OF(system, step, results)])
    if not is_conservative(f):
        return None, {"kind": "solutions", "cases": [{"solutions": [], "complete": True}]}
    return system.value(scalar_potential(f, chart).subs(back))


def line_integral(system, step, results):
    from sympy.vector import ParametricRegion, vector_integrate
    curve, t = CURVE(system, step, results), system.build(step["variable"], results)
    region = ParametricRegion(tuple(curve), (t, system.build(step["from"], results), system.build(step["to"], results)))
    if "of" not in step:
        return system.value(vector_integrate(S.Integer(1), region))
    chart, there, _ = space(step, COORDINATES(system, step, results))
    return system.value(vector_integrate(vector(chart, [S.sympify(e).subs(there, simultaneous=True) for e in OF(system, step, results)]), region))


def surface_integral(system, step, results):
    """From the definition: vector_integrate chooses the order of the parameters, and with it the sign, by itself."""
    r, ranges = S.Matrix(SURFACE(system, step, results)), system.build(step["ranges"], results)
    normal = r.diff(ranges[0][0]).cross(r.diff(ranges[1][0]))
    if "of" in step:
        place = dict(zip(COORDINATES(system, step, results), r))
        inside = S.Matrix(OF(system, step, results)).subs(place, simultaneous=True).dot(normal)
    else:
        inside = S.sqrt(S.simplify(normal.dot(normal)))
    return system.value(S.integrate(S.simplify(inside), *(tuple(x) for x in ranges)))


# ---------------------------------------------------------------- curves and surfaces

def curve(system, step, results):
    r, t, name = S.Matrix(CURVE(system, step, results)), system.build(step["variable"], results), step["operation"]
    if len(r) == 2:
        r = r.col_join(S.Matrix([0]))
    a, b = r.diff(t), r.diff(t, 2)
    length = lambda v: S.sqrt(S.simplify(v.dot(v)))
    if name == "curve_curvature":
        return system.value(S.simplify(length(a.cross(b)) / length(a) ** 3))
    if name == "curve_torsion":
        return system.value(S.simplify(a.cross(b).dot(r.diff(t, 3)) / length(a.cross(b)) ** 2))
    tangent = (a / length(a)).applyfunc(S.simplify)
    normal = (tangent.diff(t) / length(tangent.diff(t))).applyfunc(S.simplify)
    return listed(system, [list(tangent), list(normal), list(tangent.cross(normal))])


def surface_curvature(system, step, results):
    r, (u, v) = S.Matrix(SURFACE(system, step, results)), COORDINATES(system, step, results)
    a, b = r.diff(u), r.diff(v)
    normal = a.cross(b)
    normal = normal / S.sqrt(S.simplify(normal.dot(normal)))
    first = S.Matrix([[a.dot(a), a.dot(b)], [a.dot(b), b.dot(b)]])
    second = S.Matrix([[r.diff(u, 2).dot(normal), r.diff(u, v).dot(normal)], [r.diff(u, v).dot(normal), r.diff(v, 2).dot(normal)]])
    shape = first.applyfunc(S.simplify).inv() * second.applyfunc(S.simplify)
    return system.value(S.simplify(shape.det() if step["operation"] == "gaussian_curvature" else shape.trace() / 2))


def eliminate(equations, parameter, letters):
    """One equation in the letters. sin and cos become two letters with s^2 + c^2 = 1."""
    s, c = S.symbols("s_ c_")
    polynomials = [S.expand_trig(e).subs({S.sin(parameter): s, S.cos(parameter): c}) for e in equations]
    if any(p.has(s, c) for p in polynomials):
        polynomials.append(s**2 + c**2 - 1)
    basis = S.groebner(polynomials, parameter, s, c, *letters, order="lex")
    return S.Eq(S.Mul(*(p for p in basis.exprs if not p.has(parameter, s, c))), 0)


def envelope(system, step, results):
    of, t = OF(system, step, results), system.build(step["variable"], results)
    return system.value(eliminate([of, S.diff(of, t)], t, COORDINATES(system, step, results)))


def implicitize(system, step, results):
    of, letters = OF(system, step, results), COORDINATES(system, step, results)
    (t,) = set().union(*(S.sympify(e).free_symbols for e in of))
    return system.value(eliminate([x - e for x, e in zip(letters, of)], t, letters))


def plane_of_curve(system, step, results):
    """The combinations of the equations in which everything but the linear terms cancels"""
    letters = COORDINATES(system, step, results)
    polynomials = [S.Poly(e.lhs - e.rhs, *letters) for e in system.build(step["equations"], results)]
    high = sorted({m for p in polynomials for m in p.monoms() if sum(m) > 1})
    planes = S.Matrix([[p.coeff_monomial(m) for p in polynomials] for m in high]).nullspace()
    if len(planes) != 1:
        raise NotImplementedError("no plane by a combination of the equations")
    return system.value(S.Eq(S.expand(sum(k * p.as_expr() for k, p in zip(planes[0], polynomials))), 0))


def flat(equation):
    return equation.lhs - equation.rhs if isinstance(equation, S.Eq) else equation


def tangent(system, step, results):
    """The first term that isn't 0 when the curve is enlarged around the point"""
    f, letters, place, h = flat(OF(system, step, results)), COORDINATES(system, step, results), system.build(step["at"], results), S.Symbol("h_")
    near = f.subs({x: p + h * (x - p) for x, p in zip(letters, place)}, simultaneous=True)
    for k in range(7):
        term = S.simplify(near.diff(h, k).subs(h, 0))
        if term != 0:
            return system.value(S.Eq(term, 0))
    raise NotImplementedError("no term up to the sixth order")


def tangent_from(system, step, results):
    f, letters, through = flat(OF(system, step, results)), COORDINATES(system, step, results), system.build(step["through"], results)
    slope = [f.diff(x) for x in letters]
    places = S.solve([f, sum(d * (q - x) for d, q, x in zip(slope, through, letters))], letters, dict=True)
    lines = [sum(d.subs(p) * (x - q) for d, q, x in zip(slope, through, letters)) for p in places]
    return system.value(S.Eq(S.Mul(*lines), 0))


def parametrize(system, step, results):
    from sympy.vector import ImplicitRegion
    equations = [flat(e) for e in system.build(step["equations"], results)]
    region = ImplicitRegion(tuple(COORDINATES(system, step, results)), equations[0] if len(equations) == 1 else tuple(equations))
    names = ("t1_", "t2_")
    return system.value(list(region.rational_parametrization(parameters=names[:len(region.variables) - 1])))


def argmax(system, step, results):
    from sympy.calculus.util import maximum
    of, x = OF(system, step, results), system.build(step["variable"], results)
    domain = S.Intersection(S.S.Reals, *(c.as_set() if c not in (S.true, S.false) else S.S.Reals for c in system.build(step["conditions"], results)))
    if x.is_nonnegative:
        domain = S.Intersection(domain, S.Interval(0, S.oo))
    places = S.solveset(S.Eq(of, maximum(of, x, domain)), x, domain)
    if not isinstance(places, S.FiniteSet) or len(places) != 1:
        return places, {"kind": "none", "why": f"unsolved: {places}"[:200]}
    return system.value(*places)


# ---------------------------------------------------------------- mechanics

def accelerations(system, step, results):
    from sympy.physics.mechanics import LagrangesMethod, dynamicsymbols
    q, v, t = system.build(step["positions"], results), system.build(step["velocities"], results), dynamicsymbols._t
    place = [dynamicsymbols(f"q{k}_") for k in range(len(q))]
    there = {**dict(zip(q, place)), **{w: p.diff(t) for w, p in zip(v, place)}, **({system.build(step["variable"], results): t} if "variable" in step else {})}
    method = LagrangesMethod(OF(system, step, results).subs(there, simultaneous=True), place)
    method.form_lagranges_equations()
    speeds = {b: a for a, b in there.items() if a in v}
    others = {b: a for a, b in there.items() if a not in v}
    return listed(system, [e.subs(speeds).subs(others) for e in method.rhs()[len(q):]])


def hamiltonian(system, step, results):
    L, v, p = OF(system, step, results), system.build(step["velocities"], results), system.build(step["momenta"], results)
    found = S.solve([S.Eq(L.diff(w), m) for w, m in zip(v, p)], v, dict=True)
    if not found:
        return None, {"kind": "none", "why": "unsolved: no velocities for the momenta"}
    return system.value(S.simplify((sum(w * m for w, m in zip(v, p)) - L).subs(found[-1])))


def poisson_bracket(system, step, results):
    (a, b), q, p = OF(system, step, results), system.build(step["positions"], results), system.build(step["momenta"], results)
    return system.value(S.simplify(sum(S.diff(a, x) * S.diff(b, y) - S.diff(a, y) * S.diff(b, x) for x, y in zip(q, p))))


def vector_potential(system, step, results):
    raise area_files.NotOffered("the vector potential of a field: sympy.vector finds scalar potentials only", "https://docs.sympy.org/latest/modules/vector/api/vectorfunctions.html")


OPERATIONS = {"vector_potential": vector_potential, "curvature": curvature, "induced_metric": induced_metric, "lie_bracket": lie_bracket, "gradient": operator, "divergence": operator, "curl": operator,
              "laplacian": operator, "potential": potential, "line_integral": line_integral, "arc_length": line_integral, "surface_integral": surface_integral,
              "surface_area": surface_integral, "curve_curvature": curve, "curve_torsion": curve, "frenet_frame": curve, "gaussian_curvature": surface_curvature,
              "mean_curvature": surface_curvature, "envelope": envelope, "implicitize": implicitize, "plane_of_curve": plane_of_curve, "tangent": tangent,
              "tangent_from": tangent_from, "parametrize": parametrize, "argmax": argmax, "accelerations": accelerations, "hamiltonian": hamiltonian,
              "poisson_bracket": poisson_bracket}

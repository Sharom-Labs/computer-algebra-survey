"""Geometry, vector calculus, and mechanics. The package ctensor has the curvatures of a metric, and vect has grad, div, curl, laplacian,
potential, and vectorpotential; the rest is written out from the definition."""
from adapter_parts import MANUAL, free, unsolved
from area_files import NotOffered

CHARTS = {"cartesian": "[{0}, {1}, {2}]", "cylindrical": "[{0}*cos({1}), {0}*sin({1}), {2}]", "spherical": "[{0}*sin({1})*cos({2}), {0}*sin({1})*sin({2}), {0}*cos({1})]"}
SIMPLE = "radcan(trigsimp({}))"
# (commands that come first, the component, how many indices). ctensor's last index is the upper one.
CURVATURE = {
    "christoffel": ("christof(false)", "mcs[i_2, i_3, i_1]", 3), "christoffel_first": ("christof(false)", "lcs[i_2, i_3, i_1]", 3),
    "riemann": ("christof(false), riemann(false)", "riem[i_2, i_4, i_3, i_1]", 4), "ricci": ("christof(false), ricci(false)", "ric[i_1, i_2]", 2),
    "einstein": ("christof(false), ricci(false), leinstein(false)", "lein[i_1, i_2]", 2), "ricci_scalar": ("christof(false), ricci(false)", "scurvature()", 0),
    "kretschmann": ("christof(false), riemann(false), lriemann(false), uriemann(false), rinvariant()", "kinvariant", 0),
}


def simple(text):
    return SIMPLE.format(text)


def items(job, s, key):
    """In brackets, so that they can be put together"""
    return [job.p(x) for x in s[key][1:]]


def rows(job, e):
    return ", ".join(job.w(["list", *row[1:]]) for row in e[1:])


def curvature(job, s):
    job.load("ctensor")
    first, component, indices = CURVATURE[s["quantity"]]
    n, text = len(s["coordinates"]) - 1, simple(component)
    for k in range(indices, 0, -1):
        text = f"makelist({text}, i_{k}, 1, {n})"
    return f"(ct_coords: {job.w(s['coordinates'])}, dim: {n}, lg: matrix({rows(job, s['metric'])}), cmetric(false), {first}, {text})"


def operator(job, s):
    job.load("vect")
    c = items(job, s, "coordinates")
    system = s.get("system", "cartesian")
    chart = f"[{', '.join(c)}]" if system == "cartesian" else f"[{CHARTS[system].format(*c) if len(c) == 3 else CHARTS[system].split(', {2}')[0].format(*c) + ']'}, {', '.join(c)}]"
    command = {"gradient": "grad", "divergence": "div", "curl": "curl", "laplacian": "laplacian"}[s["operation"]]
    return f"(scalefactors({chart}), {simple(f'ev(express({command}({job.w(s['of'])})), diff)')})"


def potential(name):
    def call(job, s):
        job.load("vect")
        return f"(scalefactors({job.w(s['coordinates'])}), {name}({job.w(s['of'])}))"
    return call


def no_potential(job, s, out):
    """Maxima says in words that there is none, and then gives what it has."""
    if any("unable to prove" in x or "not" in x for x in out["said"]):
        return unsolved(" ".join(out["said"]))


def along(job, s):
    """The derivative of a curve by its variable"""
    return [f"diff({c}, {job.name(s)})" for c in items(job, s, "curve")]


def span(job, s):
    return f"{job.name(s)}, {job.w(s['from'])}, {job.w(s['to'])}"


def dot(a, b):
    return "(" + " + ".join(f"({x})*({y})" for x, y in zip(a, b)) + ")"


def cross(a, b):
    return [f"(({a[i]})*({b[j]}) - ({a[j]})*({b[i]}))" for i, j in ((1, 2), (2, 0), (0, 1))]


def line_integral(job, s):
    places = ", ".join(f"{a} = {b}" for a, b in zip(items(job, s, "coordinates"), items(job, s, "curve")))
    return f"integrate({simple(f'subst([{places}], {job.w(s['of'])}) . [{', '.join(along(job, s))}]')}, {span(job, s)})"


def arc_length(job, s):
    return f"integrate({simple(f'sqrt({dot(along(job, s), along(job, s))})')}, {span(job, s)})"


def surface(job, s):
    ranges, r = s["ranges"][1:], items(job, s, "surface")
    u, v = (job.w(x[1]) for x in ranges)
    normal = cross([f"diff({c}, {u})" for c in r], [f"diff({c}, {v})" for c in r])
    if "of" in s:
        places = ", ".join(f"{a} = {b}" for a, b in zip(items(job, s, "coordinates"), r))
        text = simple(f"subst([{places}], {job.w(s['of'])}) . [{', '.join(normal)}]")
    else:
        text = f"trigsimp(sqrt(trigsimp({dot(normal, normal)})))"
    for x in reversed(ranges):
        text = f"integrate({text}, {', '.join(map(job.w, x[1:]))})"
    return text


def frame(job, s, result):
    """A curve: its derivatives, and the cross product of the first two. A curve in the plane is one in space at height 0."""
    t, r = job.name(s), items(job, s, "curve")
    r += ["0"] * (3 - len(r))
    text = f"block([d_1, d_2, d_3, c_1, n_1, n_2], d_1: diff([{', '.join(r)}], {t}), d_2: diff(d_1, {t}), d_3: diff(d_2, {t}), "
    text += f"c_1: trigsimp([{', '.join(cross(['d_1[1]', 'd_1[2]', 'd_1[3]'], ['d_2[1]', 'd_2[2]', 'd_2[3]']))}]), n_1: trigsimp(d_1 . d_1), n_2: trigsimp(c_1 . c_1), "
    return text + simple(result) + ")"


def shape(job, s, result):
    """First and second fundamental forms of a surface"""
    u, v = items(job, s, "coordinates")
    r = f"[{', '.join(items(job, s, 'surface'))}]"
    text = f"block([a_1, b_1, n_1, n_2, e_1, f_1, g_1, l_1, m_1, k_1], a_1: diff({r}, {u}), b_1: diff({r}, {v}), n_1: trigsimp([{', '.join(cross(['a_1[1]', 'a_1[2]', 'a_1[3]'], ['b_1[1]', 'b_1[2]', 'b_1[3]']))}]), n_2: sqrt(trigsimp(n_1 . n_1)), "
    text += f"e_1: a_1 . a_1, f_1: a_1 . b_1, g_1: b_1 . b_1, l_1: diff(a_1, {u}) . n_1/n_2, m_1: diff(a_1, {v}) . n_1/n_2, k_1: diff(b_1, {v}) . n_1/n_2, "
    return text + simple(result) + ")"


def flat(job, e):
    return job.w(["subtract", *e[1:]] if e[0] == "eq" else e)


def parameter(job, s):
    return next(job.names.there[x] for x in job.symbols if x not in s["coordinates"])


def without(job, s, t, equations):
    """One equation without the parameter, from the elimination ideal, where sine and cosine of the parameter are symbols of their own"""
    job.load("grobner")
    names = ", ".join(items(job, s, "coordinates"))
    e = f"subst([sin({t}) = s_1, cos({t}) = c_1], trigexpand([{', '.join(equations)}]))"
    return f"block([e_1: map(num, map(ratsimp, {e}))], first(if freeof(s_1, c_1, e_1) then poly_elimination_ideal(e_1, 1, [{t}, {names}]) else poly_elimination_ideal(endcons(s_1^2 + c_1^2 - 1, e_1), 2, [s_1, c_1, {names}])) = 0)"


def envelope(job, s):
    f, t = flat(job, s["of"]), job.name(s)
    return without(job, s, t, [f, f"diff({f}, {t})"])


def implicitize(job, s):
    return without(job, s, parameter(job, s), [f"{a} - {b}" for a, b in zip(items(job, s, "coordinates"), items(job, s, "of"))])


def tangent(job, s):
    c, p = items(job, s, "coordinates"), items(job, s, "at")
    places = f"[{', '.join(f'{a} = {b}' for a, b in zip(c, p))}]"
    slope = " + ".join(f"subst({places}, diff({flat(job, s['of'])}, {a}))*({a} - {b})" for a, b in zip(c, p))
    return f"{simple(slope)} = 0"


def tangent_from(job, s):
    c, q, f = items(job, s, "coordinates"), items(job, s, "through"), flat(job, s["of"])
    slope = [f"diff({f}, {a})" for a in c]
    at = f"solve([{f}, {dot(slope, [f'({b} - {a})' for a, b in zip(c, q)])}], [{', '.join(c)}])"
    line = " + ".join(f"subst(p_1, {d})*({a} - {b})" for d, a, b in zip(slope, c, q))
    return f"apply(\"*\", map(lambda([p_1], ratsimp({line})), {at})) = 0"


def accelerations(job, s):
    q, v, l = items(job, s, "positions"), items(job, s, "velocities"), job.w(s["of"])
    a = [f"a_{k + 1}" for k in range(len(q))]
    total = lambda f: " + ".join([f"diff({f}, {x})*{y}" for x, y in [*zip(q, v), *zip(v, a)]] + ([f"diff({f}, {job.name(s)})"] if "variable" in s else []))
    equations = ", ".join(f"{total(f'diff({l}, {y})')} = diff({l}, {x})" for x, y in zip(q, v))
    return f"{simple(f'map(rhs, flatten(solve([{equations}], [{', '.join(a)}])))')}"


def hamiltonian(job, s):
    q, v, p, l = *(items(job, s, k) for k in ("positions", "velocities", "momenta")), job.w(s["of"])
    found = f"solve([{', '.join(f'{b} = diff({l}, {a})' for a, b in zip(v, p))}], [{', '.join(v)}])"
    return simple(f"subst(last({found}), {dot(p, v)} - ({l}))")


def poisson(job, s):
    a, b = items(job, s, "of")
    return simple(" + ".join(f"diff({a}, {q})*diff({b}, {p}) - diff({a}, {p})*diff({b}, {q})" for q, p in zip(items(job, s, "positions"), items(job, s, "momenta"))))


def lie(job, s):
    x, (f, g) = items(job, s, "coordinates"), ([job.p(c) for c in v[1:]] for v in s["of"][1:])
    return "[" + ", ".join(simple(" + ".join(f"({f[j]})*diff({g[i]}, {x[j]}) - ({g[j]})*diff({f[i]}, {x[j]})" for j in range(len(x)))) for i in range(len(x))) + "]"


def induced(job, s):
    r, x = job.w(s["surface"]), job.w(s["coordinates"])
    return simple(f"transpose(jacobian({r}, {x})) . matrix({rows(job, s['metric'])}) . jacobian({r}, {x})")


def absent(what):
    def refuse(job, s):
        raise NotOffered(what, MANUAL)
    return refuse


def without_velocities(job, s, out):
    """solve may give v = (a formula that still has v)."""
    return unsolved(out["text"]) if free(job.reader.read(out["tree"]), s["velocities"][1:]) else None


CALLS = {
    "curvature": curvature, "induced_metric": induced, "lie_bracket": lie, "gradient": operator, "divergence": operator, "curl": operator, "laplacian": operator, "potential": potential("potential"), "vector_potential": potential("vectorpotential"),
    "line_integral": line_integral, "arc_length": arc_length, "surface_integral": surface, "surface_area": surface,
    "curve_curvature": lambda job, s: frame(job, s, "sqrt(n_2)/n_1^(3/2)"), "curve_torsion": lambda job, s: frame(job, s, "c_1 . d_3/n_2"),
    "frenet_frame": lambda job, s: frame(job, s, f"[d_1/sqrt(n_1), [{', '.join(cross(['c_1[1]', 'c_1[2]', 'c_1[3]'], ['d_1[1]', 'd_1[2]', 'd_1[3]']))}]/sqrt(n_1*n_2), c_1/sqrt(n_2)]"),
    "gaussian_curvature": lambda job, s: shape(job, s, "(l_1*k_1 - m_1^2)/(e_1*g_1 - f_1^2)"), "mean_curvature": lambda job, s: shape(job, s, "(e_1*k_1 - 2*f_1*m_1 + g_1*l_1)/(2*(e_1*g_1 - f_1^2))"),
    "envelope": envelope, "implicitize": implicitize, "tangent": tangent, "tangent_from": tangent_from, "accelerations": accelerations, "hamiltonian": hamiltonian, "poisson_bracket": poisson,
    "argmax": absent("exact maxima of functions that aren't linear"), "parametrize": absent("parametrizations of curves and surfaces"),
}
def no_tangent(job, s, out):
    """0 = 0 at a point where the curve crosses itself or has a cusp"""
    got = job.reader.read(out["tree"])
    return unsolved(out["text"]) if got and got[0] == "eq" and got[1] == got[2] else None


ANSWERS = {"tangent": no_tangent, "hamiltonian": without_velocities, "potential": no_potential, "vector_potential": no_potential}

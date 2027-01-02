"""Geometry, vector calculus, and mechanics. gradient, divergence, and laplacian are FriCAS's own, for Cartesian coordinates; what has no
function of its own is written out from its definition, with D, integrate, and simplify. Curvatures of a metric would need a program."""
from adapter_parts import MANUAL, free, unsolved, value
from area_files import NotOffered

CALCULUS = "MultiVariableCalculusFunctions(Symbol, EXPR(INT), VECTOR(EXPR(INT)), VECTOR(Symbol))"


def items(job, s, key):
    """In brackets, so that they can be put together"""
    return [job.p(x) for x in s[key][1:]]


def fields(job, s, key):
    """Components of a vector, a curve, or a surface, as expressions, because D doesn't take a number"""
    return [f"{job.e(x)}" if isinstance(x, (int, list)) else job.p(x) for x in s[key][1:]]


def typed(text):
    return f"({text})::EXPR(INT)"


def simple(text):
    return f"simplify({typed(text)})"


def coordinates(job, s):
    return f"vector([{', '.join(chr(39) + c for c in items(job, s, 'coordinates'))}])"


def cartesian(s):
    if s.get("system", "cartesian") != "cartesian":
        raise NotOffered("vector calculus in other coordinates", f"{MANUAL}MultiVariableCalculusFunctions.html")


def vector(job, s, key="of"):
    return f"vector([{', '.join(job.e(x) for x in s[key][1:])}])"


def operator(function, of_vector):
    def call(job, s):
        cartesian(s)
        return f"{function}({vector(job, s) if of_vector else job.e(s['of'])}, {coordinates(job, s)})${CALCULUS}", {"all": "entries(R)" if function == "gradient" else "R"}
    return call


def curl(job, s):
    cartesian(s)
    f, x = fields(job, s, "of"), items(job, s, "coordinates")
    if len(x) == 2:
        return simple(f"D({f[1]}, {x[0]}) - D({f[0]}, {x[1]})")
    return "[" + ", ".join(simple(f"D({f[j]}, {x[i]}) - D({f[i]}, {x[j]})") for i, j in ((1, 2), (2, 0), (0, 1))) + "]"


def along(job, s):
    """The derivative of a curve by its variable"""
    return [f"D({c}, {job.name(s)})" for c in fields(job, s, "curve")]


def dot(a, b):
    return "(" + " + ".join(f"({x})*({y})" for x, y in zip(a, b)) + ")"


def cross(a, b):
    return [f"(({a[i]})*({b[j]}) - ({a[j]})*({b[i]}))" for i, j in ((1, 2), (2, 0), (0, 1))]


def between(job, text, x, low, high):
    return f"integrate({text}, {x} = {low}..{high}{', "noPole"' if job.style == 'other' else ''})"


def put(job, s, key, place):
    """The field on the curve or surface"""
    places = f"[{', '.join(f'{a} = {b}' for a, b in zip(items(job, s, 'coordinates'), fields(job, s, place)))}]"
    return [f"eval({typed(c)}, {places})" for c in items(job, s, key)]


def line_integral(job, s):
    return between(job, simple(dot(put(job, s, "of", "curve"), along(job, s))), job.name(s), job.p(s["from"]), job.p(s["to"]))


def arc_length(job, s):
    return between(job, f"simplify(sqrt({simple(dot(along(job, s), along(job, s)))}))", job.name(s), job.p(s["from"]), job.p(s["to"]))


def surface(job, s):
    ranges, r = s["ranges"][1:], fields(job, s, "surface")
    u, v = (job.w(x[1]) for x in ranges)
    normal = cross([f"D({c}, {u})" for c in r], [f"D({c}, {v})" for c in r])
    text = simple(dot(put(job, s, "of", "surface"), normal)) if "of" in s else f"simplify(sqrt({simple(dot(normal, normal))}))"
    for x in reversed(ranges):
        text = between(job, typed(text), job.w(x[1]), job.p(x[2]), job.p(x[3]))
    return text


def derivatives(job, s):
    r = fields(job, s, "curve")
    r += ["0::EXPR(INT)"] * (3 - len(r))
    return [[typed(f"D({c}, {job.name(s)}, {k})") for c in r] for k in (1, 2, 3)]


def curve_curvature(job, s):
    a, b, _ = derivatives(job, s)
    c = cross(a, b)
    return simple(f"sqrt({simple(dot(c, c))})/sqrt({simple(dot(a, a))})^3")


def curve_torsion(job, s):
    a, b, d = derivatives(job, s)
    c = cross(a, b)
    return simple(f"{dot(c, d)}/{dot(c, c)}")


def frenet(job, s):
    a, b, _ = derivatives(job, s)
    c = cross(a, b)
    one, two = f"sqrt({simple(dot(a, a))})", f"sqrt({simple(dot(c, c))})"
    row = lambda v, size: "[" + ", ".join(simple(f"{x}/({size})") for x in v) + "]"
    return f"[{row(a, one)}, {row(cross(c, a), f'{one}*{two}')}, {row(c, two)}]"


def shape(result):
    """From the first and second fundamental forms of a surface; the normal isn't divided by its length, which is the square root of zzn"""
    def call(job, s):
        u, v = items(job, s, "coordinates")
        r = fields(job, s, "surface")
        a, b = [f"D({c}, {u})" for c in r], [f"D({c}, {v})" for c in r]
        n = cross(a, b)
        second = lambda x, y: simple(dot([f"D({c}, {y})" for c in x], n))
        return f"(zz1 := {simple(dot(a, a))}; zz2 := {simple(dot(a, b))}; zz3 := {simple(dot(b, b))}; zz4 := {second(a, u)}; zz5 := {second(a, v)}; zz6 := {second(b, v)}; zz7 := {simple(dot(n, n))}; simplify({result}))"
    return call


def flat(job, e):
    return job.w(["subtract", *e[1:]] if e[0] == "eq" else e)


def tangent(job, s):
    c, p = items(job, s, "coordinates"), items(job, s, "at")
    places = f"[{', '.join(f'{a} = {b}' for a, b in zip(c, p))}]"
    f = typed(flat(job, s["of"]))
    return " + ".join(f"eval(D({f}, {a}), {places})*({a} - {b})" for a, b in zip(c, p)) + " = 0"


def accelerations(job, s):
    q, v, l = items(job, s, "positions"), items(job, s, "velocities"), typed(job.w(s["of"]))
    a = [f"zza{k + 1}" for k in range(len(q))]
    total = lambda f: " + ".join([f"D({f}, {x})*{y}" for x, y in [*zip(q, v), *zip(v, a)]] + ([f"D({f}, {job.name(s)})"] if "variable" in s else []))
    equations = ", ".join(f"{total(f'D({l}, {y})')} = D({l}, {x})" for x, y in zip(q, v))
    return f"solve([{equations}], [{', '.join(a)}])"


def solved_for(job, s, out):
    got = value(job, out)
    if got is None or got == ["list"]:
        return unsolved(out["text"])
    first = got[1][1:] if got[1][0] == "list" else got[1:]
    found = {e[1]: e[2] for e in first if e[0] == "eq" and isinstance(e[1], str)}
    wanted = [job.names.constant(f"A{k + 1}") for k in range(len(s["positions"]) - 1)]
    return {"kind": "value", "value": ["list", *(found[w] for w in wanted)]} if all(w in found for w in wanted) else unsolved(out["text"])


def hamiltonian(job, s):
    q, v, p, l = *(items(job, s, k) for k in ("positions", "velocities", "momenta")), typed(job.w(s["of"]))
    found = f"solve([{', '.join(f'{b} = D({l}, {a})' for a, b in zip(v, p))}], [{', '.join(v)}])"
    return f"(zz1 := {found}; simplify(eval({typed(f'{dot(p, v)} - {l}')}, zz1.1)))"


def poisson(job, s):
    a, b = (f"({x})" for x in fields(job, s, "of"))
    return simple(" + ".join(f"D({a}, {q})*D({b}, {p}) - D({a}, {p})*D({b}, {q})" for q, p in zip(items(job, s, "positions"), items(job, s, "momenta"))))


def lie(job, s):
    x, (f, g) = items(job, s, "coordinates"), (fields(job, {"of": v}, "of") for v in s["of"][1:])
    return "[" + ", ".join(simple(" + ".join(f"{f[j]}*D({g[i]}, {x[j]}) - {g[j]}*D({f[i]}, {x[j]})" for j in range(len(x)))) for i in range(len(x))) + "]"


def induced(job, s):
    r, x, g = fields(job, s, "surface"), items(job, s, "coordinates"), [[job.p(c) for c in row[1:]] for row in s["metric"][1:]]
    entry = lambda a, b: simple(" + ".join(f"{g[i][j]}*D({r[i]}, {a})*D({r[j]}, {b})" for i in range(len(r)) for j in range(len(r)) if g[i][j] != "0"))
    return "matrix([" + ", ".join("[" + ", ".join(entry(a, b) for b in x) + "]" for a in x) + "])"


def absent(what):
    def refuse(job, s):
        raise NotOffered(what, MANUAL)
    return refuse


CALLS = {
    "curvature": absent("curvatures of a metric"), "induced_metric": induced, "lie_bracket": lie, "gradient": operator("gradient", False), "divergence": operator("divergence", True), "laplacian": operator("laplacian", False), "curl": curl,
    "potential": absent("the potential of a vector field"), "vector_potential": absent("the potential of a vector field"), "line_integral": line_integral, "arc_length": arc_length, "surface_integral": surface, "surface_area": surface,
    "curve_curvature": curve_curvature, "curve_torsion": curve_torsion, "frenet_frame": frenet, "gaussian_curvature": shape("(zz4*zz6 - zz5^2)/(zz7*(zz1*zz3 - zz2^2))"),
    "mean_curvature": shape("(zz1*zz6 - 2*zz2*zz5 + zz3*zz4)/(2*(zz1*zz3 - zz2^2)*sqrt(zz7))"), "tangent": tangent, "accelerations": accelerations, "hamiltonian": hamiltonian, "poisson_bracket": poisson,
    "envelope": absent("envelopes"), "implicitize": absent("implicit equations of curves with sines"), "tangent_from": absent("tangents through a point"), "parametrize": absent("parametrizations of curves and surfaces"), "plane_of_curve": absent("the plane of a curve"),
}
def no_tangent(job, s, out):
    """0 = 0 at a point where the curve crosses itself or has a cusp"""
    got = value(job, out)
    return unsolved(out["text"]) if got and got[0] == "eq" and got[1] == got[2] else None


ANSWERS = {"tangent": no_tangent, "accelerations": solved_for}

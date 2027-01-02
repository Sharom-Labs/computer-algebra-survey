"""Special functions, derivatives of unknown functions, products, and expansions. Verin has no transforms, residues, contour integrals,
extreme values, variational calculus, or probability, so those operations are not offered."""
import verin as V
from area_files import NotOffered
from expressions import walk
from verin import special


def _ordered(name, key):
    return lambda order, x: getattr(special, name)(x, **{key: order})


def _binomial(n, k):
    """The adapter writes factorials with the gamma function, so binomial coefficients too."""
    g = special.gamma_function
    return g(n + 1) / (g(k + 1) * g(n - k + 1))


HEADS = {
    "polylog": _ordered("polylog", "order"), "polygamma": _ordered("polygamma", "order"), "digamma": lambda x: special.polygamma(x, order=0),
    "gamma_upper": _ordered("gamma_upper", "s"), "gamma_lower": _ordered("gamma_lower", "s"),
    "bessel_j": _ordered("bessel_first_kind", "order"), "bessel_y": _ordered("bessel_second_kind", "order"),
    "bessel_i": _ordered("modified_bessel_first_kind", "order"), "bessel_k": _ordered("modified_bessel_second_kind", "order"),
    "legendre_p": _ordered("legendre", "degree"), "hermite_h": _ordered("hermite_physicists", "degree"),
    "chebyshev_t": _ordered("chebyshev_first_kind", "degree"), "chebyshev_u": _ordered("chebyshev_second_kind", "degree"),
    "laguerre_l": lambda n, x, a=0: special.laguerre(x, degree=n, alpha=a), "beta": special.beta_function, "hurwitz_zeta": lambda s, a: special.zeta_function(s, a=a),
    "airy_ai": special.airy_ai, "airy_bi": special.airy_bi, "hyper": lambda a, b, z: special.hypergeometric(z, upper=a, lower=b), "binomial": _binomial,
    "elliptic_k": lambda m: special.elliptic_integral_first_kind(parameter=m), "elliptic_e": lambda m: special.elliptic_integral_second_kind(parameter=m),
    "elliptic_f": lambda phi, m: special.elliptic_integral_first_kind(phi, parameter=m), "elliptic_e_incomplete": lambda phi, m: special.elliptic_integral_second_kind(phi, parameter=m),
    "fresnel_s": special.fresnel_sine, "fresnel_c": special.fresnel_cosine, "Shi": special.hyperbolic_sine_integral, "Chi": special.hyperbolic_cosine_integral,
}


def _swapped(name):
    return lambda a: [name, a[1], a[0]] if len(a) == 2 else ["opaque", name, *a]


def _elliptic(name, complete, incomplete):
    def read(a):
        if a and isinstance(a[-1], list) and a[-1][:2] == ["eq", "parameter"]:
            return [complete, a[-1][2]] if len(a) == 1 else [incomplete, a[0], a[-1][2]]
        return ["opaque", name, *a]
    return read


SETS = {"ℝ": lambda x: ["eq", ["im", x], 0], "ℤ": lambda x: ["eq", x, ["floor", ["re", x]]], "ℂ": lambda x: ["const", "true"],
        **{f"{name}Reals": lambda x, sign=sign: ["and", ["eq", ["im", x], 0], [sign, ["re", x], 0]]
           for name, sign in (("Positive", "gt"), ("Negative", "lt"), ("Nonnegative", "ge"), ("Nonpositive", "le"))}}


def _element(a):
    """x ∈ ℝ as a condition; the parser hands over the set as text."""
    for name, condition in SETS.items():
        if a[1][2] in (name, f"['opaque', 'set', '{name}']"):
            return condition(a[0])
    return ["opaque", "element_of", *a]


READ = {
    "element_of": _element, "airy_ai": lambda a: ["airy_ai", *a], "airy_bi": lambda a: ["airy_bi", *a],
    "bessel_first_kind": _swapped("bessel_j"), "bessel_second_kind": _swapped("bessel_y"), "modified_bessel_first_kind": _swapped("bessel_i"),
    "modified_bessel_second_kind": _swapped("bessel_k"), "legendre": _swapped("legendre_p"), "hermite_physicists": _swapped("hermite_h"),
    "chebyshev_first_kind": _swapped("chebyshev_t"), "chebyshev_second_kind": _swapped("chebyshev_u"),
    "laguerre": lambda a: ["laguerre_l", a[1], a[0], *a[2:]], "beta_function": lambda a: ["beta", *a],
    "hypergeometric": lambda a: ["hyper", a[1], a[2], a[0]],
    "elliptic_integral_first_kind": _elliptic("elliptic_integral_first_kind", "elliptic_k", "elliptic_f"),
    "elliptic_integral_second_kind": _elliptic("elliptic_integral_second_kind", "elliptic_e", "elliptic_e_incomplete"),
}


def _partial(e):
    """f′(3) as partial(f, [1], 3), where no differential equation is solved."""
    if not isinstance(e, list) or e[0] in ("const", "decimal", "ref"):
        return e
    if e[0] == "derivative" and isinstance(e[1], list) and e[1][0] == "call" and len(e[1]) == 3 and e[1][2] == e[2]:
        return ["partial", e[1][1], ["list", e[3]], _partial(e[2])]
    return [e[0], *map(_partial, e[1:])]


def _usual(system, step, results):
    """The adapter's own call; an integral or a sum without a value is an answer, and derivatives of unknown functions are read in the other form."""
    if getattr(system, "inside", False):
        return None
    system.inside = True
    try:
        return _read(system, step, *system.run(step, results))
    finally:
        system.inside = False


def _read(system, step, x, answer):
    if answer["kind"] != "value":
        return x, answer
    if answer["value"][:2] == ["opaque", "no_limit"] if isinstance(answer["value"], list) else False:
        if step["operation"] in ("integrate", "sum", "product"):
            return x, {"kind": "none", "why": f"does not converge: {answer['text']}"[:300]}
    if system.functions:
        answer = {**answer, "value": _partial(answer["value"])}
    return x, answer


def _product(system, step, results):
    g = lambda key: system.build(step[key], results)
    return _read(system, step, *system.value(g("of").product(g("variable"), over=(g("from"), g("to")))))


def _differentiate(system, step, results):
    if isinstance(step.get("order"), (str, list)):
        raise NotOffered("a derivative whose order is a letter", "the docstring of derivative: how many times, at least 0; a letter is refused")
    return _usual(system, step, results)


def _series(system, step, results):
    if "side" not in step:
        return _usual(system, step, results)
    g = lambda key: system.build(step[key], results)
    return _read(system, step, *system.value(g("of").series_expansion(g("variable"), at=g("at"), up_to=step["order"] - 1, side=step["side"]).without_big_o()))


def _series_several(system, step, results):
    """Total degree: the series in one letter that scales all steps from the point."""
    g, t = lambda key: system.build(step[key], results), V.Symbol("tq", domain=V.Reals)
    steps = {x: a + t * (x - a) for x, a in zip(g("variables"), g("at"))}
    return system.value(g("of").substitute(steps).series_expansion(t, at=V.Integer(0), up_to=step["order"] - 1).without_big_o().substitute({t: V.Integer(1)}))


def _expansion(system, step, results):
    """The expansion in powers of 1/x: higher powers are asked for until there are enough terms."""
    g = lambda key: system.build(step[key], results)
    for power in range(step["terms"], 4 * step["terms"] + 1):
        x, answer = system.value(g("of").series_expansion(g("variable"), at=g("at"), up_to=power).without_big_o())
        e = answer["value"]
        if any(isinstance(p, list) and p[0] == "opaque" for p in walk(e)) or (len(e) - 1 if isinstance(e, list) and e[0] == "add" else 1) >= step["terms"]:
            break
    return x, answer


def _lacks(what, where="no such name in the package at this commit"):
    def operation(system, step, results):
        raise NotOffered(what, where)
    return operation


LACKS = {
    "residue": "residues", "contour_integral": "contour integrals", "minimum": "extreme values", "maximum": "extreme values", "infimum": "extreme values", "euler_lagrange": "variational calculus",
    "converges": "the convergence of a series", **{op: "integral transforms" for op in ("laplace_transform", "inverse_laplace_transform", "fourier_transform", "mellin_transform")},
    "z_transform": "Z-transforms", "inverse_z_transform": "Z-transforms",
    **{op: "probability" for op in ("probability", "expectation", "variance", "covariance", "density", "mass", "distribution_function", "quantile")},
}

OPERATIONS = {**{op: _lacks(what) for op, what in LACKS.items()}, "limit_several": _lacks("a limit in several variables", "the docstring of limit: one variable"), **{op: _usual for op in ("integrate", "limit", "sum", "compute", "simplify")}, "differentiate": _differentiate, "series": _series, "series_several": _series_several,
              "product": _product, "asymptotic_expansion": _expansion}

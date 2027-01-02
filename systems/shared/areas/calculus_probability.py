"""Calculus with transforms, residues, and unknown functions, and probability, with SymPy's interface.

An operation that exists but gives up with NotImplementedError is an answer ("can't decide"), not a missing operation.
"""
import sympy as S
import sympy.stats as P
from area_files import NotOffered
from expressions import parse
from sympy.calculus.euler import euler_equations

HEADS = {
    "legendre_p": S.legendre, "hermite_h": S.hermite, "laguerre_l": lambda n, x, a=0: S.assoc_laguerre(n, a, x) if a != 0 else S.laguerre(n, x), "chebyshev_t": S.chebyshevt,
    "chebyshev_u": S.chebyshevu, "beta": S.beta, "hurwitz_zeta": S.zeta, "harmonic": S.harmonic, "dirac_delta": S.DiracDelta, "rising_factorial": S.rf,
    "falling_factorial": S.ff, "arcoth": S.acoth, "airy_ai_prime": S.airyaiprime, "airy_bi_prime": S.airybiprime, "hyper": S.hyper, "elliptic_e_incomplete": S.elliptic_e,
}


def _derivative(system, x):
    """Derivatives of an unknown function as partial(f, [orders], places...) where no differential equation is solved."""
    f, a = x.expr, x.expr.args
    if getattr(system, "partial_form", False) and f.func.__name__ in system.functions and all(v in a for v in x.variables):
        return ["partial", f.func.__name__, ["list", *(x.variables.count(v) for v in a)], *map(system.read, a)]
    tree = system.read(f)
    for v, n in x.variable_count:
        tree = ["derivative", tree, system.read(v), int(n) if S.sympify(n).is_Integer else system.read(n)]
    return tree


def _at(system, x):
    places = dict(zip(x.variables, x.point))
    inner = _derivative(system, x.expr) if isinstance(x.expr, S.Derivative) else None
    if inner and inner[0] == "partial":
        return [*inner[:3], *(system.read(a.subs(places)) for a in x.expr.expr.args)]
    return ["at", system.read(x.expr), system.read(x.variables[0]), system.read(x.point[0])] if len(x.variables) == 1 else ["opaque", "Subs", str(x)]


def _renamed(name):
    return lambda system, x: [name, *map(system.read, x.args)]


def _zeta(system, x):
    return ["hurwitz_zeta" if len(x.args) == 2 else "zeta", *map(system.read, x.args)]


READ = {
    "ConditionSet": lambda system, x: ["opaque", "ConditionSet", *map(system.read, x.args[:2])],  # an equation that is left unsolved
    "Derivative": _derivative, "Subs": _at, "zeta": _zeta, "beta": _renamed("beta"),
    "atan2": lambda system, x: ["arg", ["add", system.read(x.args[1]), ["multiply", ["const", "i"], system.read(x.args[0])]]],
    "legendre": _renamed("legendre_p"), "hermite": _renamed("hermite_h"), "laguerre": _renamed("laguerre_l"), "chebyshevt": _renamed("chebyshev_t"), "chebyshevu": _renamed("chebyshev_u"),
    "assoc_laguerre": lambda system, x: ["laguerre_l", system.read(x.args[0]), system.read(x.args[2]), system.read(x.args[1])],
    "DiracDelta": lambda system, x: ["dirac_delta", system.read(x.args[0])] if len(x.args) == 1 else ["opaque", "DiracDelta", *map(system.read, x.args)],
    "RisingFactorial": _renamed("rising_factorial"), "FallingFactorial": _renamed("falling_factorial"), "acoth": _renamed("arcoth"), "airyaiprime": _renamed("airy_ai_prime"),
    "airybiprime": _renamed("airy_bi_prime"), "elliptic_e": lambda system, x: ["elliptic_e" if len(x.args) == 1 else "elliptic_e_incomplete", *map(system.read, x.args)],
}


def _gives_up(error):
    return None, {"kind": "none", "why": " ".join(f"can't decide: {error}".split())[:300]}


def _read(x, answer):
    """nan says that there is no value, and so do bounds between which the values keep moving."""
    if x is S.nan:
        return x, {"kind": "none", "why": "the value does not exist (nan)"}
    if isinstance(x, S.Basic) and x.has(S.AccumBounds):
        return x, {"kind": "none", "why": f"the limit does not exist: {x}"[:300]}
    return x, answer


def _asked(system, call):
    """The system's own answer, or that it gives up."""
    try:
        return _read(*system.value(call()))
    except NotImplementedError as error:
        return _gives_up(error)


def _usual(system, step, results):
    """The adapter's own call; here only derivatives of unknown functions are read in the other form, and giving up is told apart."""
    if getattr(system, "inside", False):
        return None
    system.inside = system.partial_form = True
    try:
        return _read(*system.run(step, results))
    except NotImplementedError as error:
        return _gives_up(error)
    finally:
        system.inside = system.partial_form = False


def _letters(system, step, results):
    return lambda key: system.build(step[key], results)


# ---------------------------------------------------------------- calculus

def _differentiate(system, step, results):
    if not isinstance(step.get("order"), (str, list)):
        return _usual(system, step, results)
    g = _letters(system, step, results)
    return _asked(system, lambda: S.diff(g("of"), (g("variable"), g("order"))).doit())


def _limit(system, step, results):
    """A limit for a complex variable is one from all directions."""
    if step.get("side", "both") == "both" and system.symbols[step["variable"]].is_extended_real is None and step["to"] not in (["const", "oo"], ["negate", ["const", "oo"]]):
        raise NotOffered("a limit from all directions in the complex plane", "the docstring of limit: from the right, from the left, or both")
    return _usual(system, step, results)


def _series(system, step, results):
    if "side" not in step:
        return _usual(system, step, results)
    g = _letters(system, step, results)
    return _asked(system, lambda: S.series(g("of"), g("variable"), g("at"), step["order"], "-" if step["side"] == "left" else "+").removeO())


def _series_several(system, step, results):
    """Total degree: the series in one letter that scales all steps from the point."""
    g, t = _letters(system, step, results), S.Dummy("t", positive=True)
    steps = {x: a + t * (x - a) for x, a in zip(g("variables"), g("at"))}
    return _asked(system, lambda: S.series(g("of").subs(steps, simultaneous=True), t, 0, step["order"]).removeO().subs(t, 1))


def _converges(system, step, results):
    g = _letters(system, step, results)
    try:
        verdict = S.Sum(g("of"), (g("variable"), g("from"), S.oo)).is_convergent()
    except NotImplementedError as error:
        return _gives_up(error)
    return verdict, {"kind": "truth", "value": bool(verdict)}


def _transform(system, step, results):
    g, op = _letters(system, step, results), step["operation"]
    f, x = g("of"), g("variable")
    if op == "inverse_laplace_transform":
        if "region" in step:
            raise NotImplementedError("an inverse transform for a region of convergence")
        return _asked(system, lambda: S.inverse_laplace_transform(f, x, g("result")))
    s = S.Dummy("s")  # the transforms find out themselves for which s they hold
    if op == "laplace_transform":
        return _asked(system, lambda: S.laplace_transform(f, x, s, noconds=True).subs(s, g("result")))
    return _asked(system, lambda: S.mellin_transform(f, x, s)[0].subs(s, g("result")))


def _fourier(system, step, results):
    """SymPy's kernel is exp(-2 pi i x k); k is then what the wanted kernel has in its place."""
    g, k = _letters(system, step, results), S.Dummy("k", real=True)
    factor, kernel = (system.build(parse(step[key]), results) for key in ("factor", "kernel"))
    return _asked(system, lambda: factor * S.fourier_transform(g("of"), g("variable"), k).subs(k, S.cancel(-kernel / (2 * S.pi * S.I * g("variable")))))


def _residue(system, step, results):
    if step["at"] in (["const", "zoo"], ["const", "oo"]):
        raise NotImplementedError("the residue at infinity")
    g = _letters(system, step, results)
    return _asked(system, lambda: S.residue(g("of"), g("variable"), g("at")))


def _extreme(system, step, results):
    g = _letters(system, step, results)
    if len(step["variables"]) > 2:
        raise NotOffered("extreme values in several variables", "the docstrings of maximum and minimum: one symbol")
    x = g("variables")[0]
    domain = S.Interval.open(0, S.oo) if x.is_positive else S.S.Reals

    def call():
        where = domain
        for c in step.get("subject_to", []):
            where = where.intersect(system.build(c, results).as_set())
        return (S.maximum if step["operation"] == "maximum" else S.minimum)(g("of"), x, where)
    return _asked(system, call)


def _euler_lagrange(system, step, results):
    g = _letters(system, step, results)
    variables = g("variables") if "variables" in step else [g("variable")]
    system.partial_form = True
    found = [e.doit() for e in euler_equations(g("of"), [system.functions[f](*variables) for f in step["functions"]], variables)]
    return system.value(found if len(found) > 1 else found[0])


def _expansion(system, step, results):
    """`series` at infinity, where n is the first power of 1/x left out: more powers are asked for until there is
    a term more than asked for, because some terms, such as -i in erfi, are exponentially small beside the others."""
    g = _letters(system, step, results)

    def call():
        for n in range(step["terms"], 4 * step["terms"] + 2):
            r = S.series(g("of"), g("variable"), g("at"), n)
            kept = r.xreplace({o: S.S.Zero for o in r.atoms(S.Order)})  # removeO leaves those inside a product
            if kept == r or len({t.as_independent(g("variable"))[1] for t in S.Add.make_args(S.expand(kept))}) > step["terms"]:
                break
        return kept if kept != 0 else r
    r, answer = _asked(system, call)
    if isinstance(r, S.Order):  # true, but none of the terms that were asked for
        answer = {"kind": "value", "value": ["add", 0, ["opaque", "Order", system.read(r.expr)]]}
    return r, answer


# ---------------------------------------------------------------- probability

def _whole_numbers(name, a, b):
    if not (a.is_Integer and b.is_Integer):
        raise NotImplementedError("a uniform distribution on integers up to a symbol")
    return P.DiscreteUniform(name, list(range(int(a), int(b) + 1)))


DISTRIBUTIONS = {
    "normal": P.Normal, "uniform": P.Uniform, "exponential": P.Exponential, "beta_distribution": P.Beta, "cauchy": P.Cauchy, "student_t": P.StudentT, "poisson": P.Poisson,
    "binomial_distribution": P.Binomial, "geometric": P.Geometric, "die": P.Die, "discrete_uniform": _whole_numbers,
    "weibull": lambda name, shape, scale: P.Weibull(name, scale, shape), "by_density": lambda name, f, x, a, b: P.ContinuousRV(x, f, S.Interval(a, b)),
    "discrete": lambda name, *pairs: P.FiniteRV(name, {v: p for v, p in pairs}),
}


def _probability(system, step, results):
    op, there = step["operation"], system.symbols
    place = there.get(step["variable"]) if "variable" in step else None
    system.symbols = dict(there)
    try:
        for name, (distribution, *parameters) in step["random"]:
            if distribution not in DISTRIBUTIONS:
                raise NotImplementedError(f"the distribution {distribution}")
            system.symbols[name] = DISTRIBUTIONS[distribution](name, *(system.build(x, results) for x in parameters))
        of, given = system.build(step["of"], results), (system.build(step["given"], results),) if "given" in step else ()
        if op == "covariance":
            return _asked(system, lambda: P.covariance(*of))
        if op in ("probability", "expectation", "variance"):
            return _asked(system, lambda: {"probability": P.P, "expectation": P.E, "variance": P.variance}[op](of, *given))
        if place is None:
            place = system.build(parse(step["variable"]), results)

        def call():
            f = {"density": P.density, "mass": P.density, "distribution_function": P.cdf, "quantile": P.quantile}[op](of)
            if isinstance(f, dict):  # a table of values
                return S.Piecewise(*((p, S.Eq(place, v)) for v, p in f.items()), (0, True))
            return f(place)
        return _asked(system, call)
    finally:
        system.symbols = there


def _lacks(what, where):
    def operation(system, step, results):
        raise NotOffered(what, where)
    return operation


OPERATIONS = {
    "limit_several": _lacks("a limit in several variables", "the docstring of limit: one variable"),
    **{op: _lacks(what, "no such name in the package") for op, what in {"contour_integral": "contour integrals", "z_transform": "Z-transforms", "inverse_z_transform": "Z-transforms"}.items()},
    **{op: _usual for op in ("integrate", "sum", "compute", "simplify")}, "limit": _limit, "differentiate": _differentiate, "series": _series, "series_several": _series_several,
    "product": lambda system, step, results: _asked(system, lambda: S.product(system.build(step["of"], results), tuple(system.build(step[k], results) for k in ("variable", "from", "to")))),
    "converges": _converges, "laplace_transform": _transform, "inverse_laplace_transform": _transform, "mellin_transform": _transform, "fourier_transform": _fourier,
    "residue": _residue, "minimum": _extreme, "maximum": _extreme, "infimum": _extreme, "euler_lagrange": _euler_lagrange, "asymptotic_expansion": _expansion,
    **{op: _probability for op in ("probability", "expectation", "variance", "covariance", "density", "mass", "distribution_function", "quantile")},
}

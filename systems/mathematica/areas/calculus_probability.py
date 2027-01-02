"""Calculus with transforms, residues, expansions, and unknown functions, and probability.

Random variables are written as Distributed[x, distribution]. A function of them is a TransformedDistribution, whose density and
quantiles the kernel is asked for. If the parameter of one distribution is another random variable, expected values are nested.
"""
import json
import re

from convert import Reader
from expressions import parse, walk

HEADS = {"airy_ai": "AiryAi", "airy_bi": "AiryBi", "airy_ai_prime": "AiryAiPrime", "airy_bi_prime": "AiryBiPrime", "legendre_p": "LegendreP", "hermite_h": "HermiteH",
         "chebyshev_t": "ChebyshevT", "chebyshev_u": "ChebyshevU", "harmonic": "HarmonicNumber", "dirac_delta": "DiracDelta", "rising_factorial": "Pochhammer", "arcoth": "ArcCoth"}
WRITE = {"laguerre_l": lambda w, a: f"LaguerreL[{', '.join(w(x) for x in ([a[0], a[2], a[1]] if len(a) == 3 else a))}]", "beta": lambda w, a: f"Beta[{w(a[0])}, {w(a[1])}]",
         "hurwitz_zeta": lambda w, a: f"HurwitzZeta[{w(a[0])}, {w(a[1])}]", "falling_factorial": lambda w, a: f"FactorialPower[{w(a[0])}, {w(a[1])}]",
         "partial": lambda w, a: f"Derivative[{', '.join(map(str, a[1][1:]))}][{w(a[0])}][{', '.join(map(w, a[2:]))}]"}


def _else_opaque(head, count, f):
    """Some functions have another meaning with more arguments."""
    return lambda r, a: f(*map(r, a)) if len(a) == count else ["opaque", head, *map(r, a)]


def _zeta(r, a):
    return ["zeta", r(a[0])] if len(a) == 1 else ["hurwitz_zeta", r(a[0]), r(a[1])] if len(a) == 2 else ["opaque", "Zeta", *map(r, a)]


def _q_digamma(r, a):
    return ["q_digamma", *map(r, a[1:])] if len(a) == 3 and a[0] == 0 else ["opaque", "QPolyGamma", *map(r, a)]


READ = {
    "QPolyGamma": _q_digamma,
    "RealAbs": lambda r, a: ["abs", r(a[0])], "RealSign": lambda r, a: ["sign", r(a[0])],
    "Sinc": _else_opaque("Sinc", 1, lambda x: ["piecewise", ["list", 1, ["eq", x, 0]], ["list", ["divide", ["sin", x], x], ["const", "true"]]]),
    "FactorialPower": _else_opaque("FactorialPower", 2, lambda x, n: ["falling_factorial", x, n]),
    "HarmonicNumber": _else_opaque("HarmonicNumber", 1, lambda n: ["harmonic", n]),
    "Beta": _else_opaque("Beta", 2, lambda a, b: ["beta", a, b]),
    "Zeta": _zeta, "HurwitzZeta": _zeta,
    "LaguerreL": lambda r, a: ["laguerre_l", r(a[0]), *map(r, a[:0:-1])],
    "KroneckerDelta": lambda r, a: ["piecewise", ["list", 1, ["eq", r(a[0]), r(a[1]) if len(a) > 1 else 0]], ["list", 0, ["const", "true"]]],
    "DiscreteDelta": _else_opaque("DiscreteDelta", 1, lambda n: ["piecewise", ["list", 1, ["eq", n, 0]], ["list", 0, ["const", "true"]]]),
}
HELP = r"""
survey$variance[distribution_, formula_] := Module[{v = Variance[distribution]}, If[FreeQ[v, Variance | Expectation | TransformedDistribution], v, formula]];
SetAttributes[survey$variance, HoldRest];
survey$below[f_, s_, x_, at_, order_] := Module[{whole = s /. part_SeriesData :> Normal[part], cut},
  If[whole === f && ! PolynomialQ[f, x], survey$unchanged[f],
    cut = If[Head[s] === SeriesData, s, whole] + O[x, at]^order;
    If[Head[cut] === SeriesData, Normal[cut], whole]]];
"""

# ---------------------------------------------------------------- calculus


def _x(job, s, key="variable"):
    return job.names.there[s[key]]


def _all(job, s):
    return [job.names.there[v] for v in s["variables"][1:]]


def _series(job, s):
    """One power more than asked for, and then cut: otherwise powers such as 5/2 are lost below 3."""
    x, at = _x(job, s), job.w(s["at"])
    side = {"right": f", Assumptions -> {x} > {at}", "left": f", Assumptions -> {x} < {at}"}.get(s.get("side"), "")
    return f"survey$below[{job.w(s['of'])}, Series[{job.w(s['of'])}, {{{x}, {at}, {s['order']}}}{side}], {x}, {at}, {s['order']}]"


def _differentiate(job, s):
    """RealAbs is the absolute value with a derivative; Abs is for complex numbers and has none."""
    if any(x[0] == "abs" for x in walk(s["of"]) if isinstance(x, list)) and all(d["domain"] != "complex" for d in job.symbols.values()):
        return f"D[ReplaceAll[{job.w(s['of'])}, Abs -> RealAbs], {{{_x(job, s)}, {job.w(s.get('order', 1))}}}]"
    return f"FullSimplify[D[{job.w(s['of'])}, {{{_x(job, s)}, {job.w(s['order'])}}}]]" if isinstance(s.get("order"), (str, list)) else None


def _compute(job, s):
    """The same for a derivative inside an expression. FunctionExpand writes derivatives of special functions by their order with known functions."""
    heads = {x[0] for x in walk(s["of"]) if isinstance(x, list)}
    if {"abs", "derivative"} <= heads and all(d["domain"] != "complex" for d in job.symbols.values()):
        return re.sub(r"\bAbs\[", "RealAbs[", job.w(s["of"]))
    if "derivative" in heads and not _unknown(job):
        return f"FunctionExpand[{job.w(s['of'])}]"


def _series_several(job, s):
    """Total degree: the series in one letter that scales all steps from the point."""
    steps = ", ".join(f"{x} -> {job.w(a)} + survey$t ({x} - {job.w(a)})" for x, a in zip(_all(job, s), s["at"][1:]))
    return f"Normal[Series[ReplaceAll[{job.w(s['of'])}, {{{steps}}}], {{survey$t, 0, {s['order'] - 1}}}]] /. survey$t -> 1"


def _inverse_laplace(job, s):
    if "region" in s:
        return f"InverseBilateralLaplaceTransform[ConditionalExpression[{job.w(s['of'])}, {job.w(s['region'])}], {_x(job, s)}, {_x(job, s, 'result')}]"
    return f"InverseLaplaceTransform[{job.w(s['of'])}, {_x(job, s)}, {_x(job, s, 'result')}]"


def _inverse_z(job, s):
    if "region" in s:
        region, parts = job.w(s["region"]), s["region"][1:]
        if s["region"][0] == "and" and [p[0] for p in parts] == ["lt", "lt"] and parts[0][2] == parts[1][1]:  # the ring as the documentation writes it
            region = f"Less[{job.w(parts[0][1])}, {job.w(parts[0][2])}, {job.w(parts[1][2])}]"
        return f"InverseBilateralZTransform[ConditionalExpression[{job.w(s['of'])}, {region}], {_x(job, s)}, {_x(job, s, 'result')}]"
    return f"InverseZTransform[{job.w(s['of'])}, {_x(job, s)}, {_x(job, s, 'result')}]"


def _fourier(job, s):
    """FourierParameters -> {1, 1} is the integral of f exp(i w x); w is then what the kernel has in its place."""
    x = _x(job, s)
    return (f"({job.w(parse(s['factor']))}) * (FourierTransform[{job.w(s['of'])}, {x}, survey$w, FourierParameters -> {{1, 1}}] "
            f"/. survey$w -> Cancel[({job.w(parse(s['kernel']))})/(I*{x})])")


def _z(job, s):
    if s.get("from", 0) != 0:
        raise NotImplementedError("a Z-transform that doesn't start at 0")
    return f"ZTransform[{job.w(s['of'])}, {_x(job, s)}, {_x(job, s, 'result')}]"


def _plain(name):
    return lambda job, s: f"{name}[{job.w(s['of'])}, {_x(job, s)}, {_x(job, s, 'result')}]"


def _contour(job, s):
    c = job.w(s["center"])
    return f"ContourIntegrate[{job.w(s['of'])}, Element[{_x(job, s)}, Circle[{{Re[{c}], Im[{c}]}}, {job.w(s['radius'])}]]]"


def _extreme(name):
    def call(job, s):
        names = s["variables"][1:]
        conditions = [job.w(c) for c in s.get("subject_to", [])] + [job.facts[u] for u in names if u in job.facts and not job.facts[u].endswith(", Reals]")]
        return f"{name}[{{{job.w(s['of'])}, {' && '.join(conditions) or 'True'}}}, {{{', '.join(_all(job, s))}}}]"
    return call


def _euler_lagrange(job, s):
    variables = _all(job, s) if "variables" in s else [_x(job, s)]
    functions = ", ".join(f"{job.names.there[f]}[{', '.join(variables)}]" for f in s["functions"])
    return f"(Needs[\"VariationalMethods`\"]; VariationalMethods`EulerEquations[{job.w(s['of'])}, {{{functions}}}, {{{', '.join(variables)}}}])"


# ---------------------------------------------------------------- probability

DISTRIBUTIONS = {"normal": "NormalDistribution[{}, {}]", "uniform": "UniformDistribution[{{{}, {}}}]", "exponential": "ExponentialDistribution[{}]", "beta_distribution": "BetaDistribution[{}, {}]",
                 "cauchy": "CauchyDistribution[{}, {}]", "student_t": "StudentTDistribution[{}]", "poisson": "PoissonDistribution[{}]", "binomial_distribution": "BinomialDistribution[{}, {}]",
                 "weibull": "WeibullDistribution[{}, {}]", "discrete_uniform": "DiscreteUniformDistribution[{{{}, {}}}]", "die": "DiscreteUniformDistribution[{{1, {}}}]",
                 "geometric": "TransformedDistribution[survey$n + 1, Distributed[survey$n, GeometricDistribution[{}]]]", "by_density": "ProbabilityDistribution[{0}, {{{1}, {2}, {3}}}]"}


def _distribution(job, d):
    name, *a = d
    if name == "discrete":
        return f"EmpiricalDistribution[{{{', '.join(job.w(p[2]) for p in a)}}} -> {{{', '.join(job.w(p[1]) for p in a)}}}]"
    if name not in DISTRIBUTIONS:
        raise NotImplementedError(f"the distribution {name}")
    return DISTRIBUTIONS[name].format(*map(job.w, a))


def _groups(s):
    """Independent variables together; one whose distribution needs an earlier one in a later group."""
    groups = [[]]
    for name, d in s["random"]:
        if any(x == n for n, _ in groups[-1] for p in d[1:] for x in walk(p)):
            groups.append([])
        groups[-1].append((name, d))
    return groups


def _list(job, group):
    return "{" + ", ".join(f"Distributed[{job.names.there[n]}, {_distribution(job, d)}]" for n, d in group) + "}"


def _mean(job, s, text):
    groups = _groups(s)
    if len(groups) > 1 and "given" in s:
        raise NotImplementedError("a condition on variables that depend on each other")
    if "given" in s:
        text = f"Conditioned[{text}, {job.w(s['given'])}]"
    for group in reversed(groups):
        text = f"Expectation[{text}, {_list(job, group)}]"
    alone = re.fullmatch(r"Expectation\[(\w+), \{Distributed\[\1, (.*)\]\}\]", text)
    return f"Mean[{alone[2]}]" if alone else text  # of the distribution itself


def _probability(job, s):
    if len(_groups(s)) > 1:
        return _mean(job, s, f"Boole[{job.w(s['of'])}]")
    event = job.w(s["of"])
    return f"Probability[{f'Conditioned[{event}, {job.w(s['given'])}]' if 'given' in s else event}, {_list(job, _groups(s)[0])}]"


def _transformed(job, s):
    groups = _groups(s)
    if len(groups) > 1:
        raise NotImplementedError("the distribution of variables that depend on each other")
    return f"TransformedDistribution[{job.w(s['of'])}, {_list(job, groups[0])}]"


def _variance(job, s):
    f = job.w(s["of"])
    formula = f"{_mean(job, s, f'({f})^2')} - {_mean(job, s, f)}^2"
    return formula if "given" in s or len(_groups(s)) > 1 else f"survey$variance[{_transformed(job, s)}, {formula}]"


def _covariance(job, s):
    a, b = map(job.w, s["of"][1:])
    return f"{_mean(job, s, f'({a})*({b})')} - {_mean(job, s, a)}*{_mean(job, s, b)}"


def _of_distribution(name):
    def call(job, s):
        v = s["variable"]
        return f"{name}[{_transformed(job, s)}, {job.names.there[v] if v in job.names.there else job.w(parse(v))}]"
    return call


def _unknown(job):
    return any(name.startswith("f") for name in job.names.back)


def _limit(job, s):
    """Without this direction, Limit takes a finite point along the real numbers only."""
    if job.symbols[s["variable"]]["domain"] == "complex" and s.get("side", "both") == "both" and s["to"] not in (["const", "oo"], ["negate", ["const", "oo"]]):
        return f"Limit[{job.w(s['of'])}, {_x(job, s)} -> {job.w(s['to'])}, Direction -> Complexes]"
    if _unknown(job) and s.get("side", "both") == "both":
        return f"Limit[{job.w(s['of'])}, {_x(job, s)} -> {job.w(s['to'])}, Analytic -> True]"


def _integrate(job, s):
    """Conditions can't be found for an unknown function, and then a definite integral stays as it is."""
    if _unknown(job) and "from" in s:
        return f"Integrate[{job.w(s['of'])}, {{{_x(job, s)}, {job.w(s['from'])}, {job.w(s['to'])}}}, GenerateConditions -> False]"


def _sum(job, s):
    """Sum says for which values of the parameters its formula holds only if it is asked to."""
    if job.style == "option":
        return f"Sum[{job.w(s['of'])}, {{{_x(job, s)}, {job.w(s['from'])}, {job.w(s['to'])}}}, GenerateConditions -> True]"


CALLS = {
    "limit": _limit, "integrate": _integrate, "sum": _sum,
    "product": lambda job, s: f"Product[{job.w(s['of'])}, {{{_x(job, s)}, {job.w(s['from'])}, {job.w(s['to'])}}}]",
    # asked again, it is asked for a single test: the documentation lists them as settings of Method
    "converges": lambda job, s: f"SumConvergence[{job.w(s['of'])}, {_x(job, s)}" + (', Method -> "RaabeTest"]' if job.style == "plain" else "]"),
    "differentiate": _differentiate, "compute": _compute,
    "limit_several": lambda job, s: f"Limit[{job.w(s['of'])}, {{{', '.join(_all(job, s))}}} -> {job.w(s['to'])}]",
    "series": _series, "series_several": _series_several,
    "inverse_series": lambda job, s: f"Normal[InverseSeries[Series[{job.w(s['of'])}, {{{_x(job, s)}, 0, {s['order'] - 1}}}], {_x(job, s, 'result')}]]",
    "laplace_transform": _plain("LaplaceTransform"), "inverse_laplace_transform": _inverse_laplace, "fourier_transform": _fourier,
    "mellin_transform": _plain("MellinTransform"), "z_transform": _z, "inverse_z_transform": _inverse_z,
    "residue": lambda job, s: f"Residue[{job.w(s['of'])}, {{{_x(job, s)}, {job.w(s['at'])}}}]", "contour_integral": _contour,
    "minimum": _extreme("MinValue"), "infimum": _extreme("MinValue"), "maximum": _extreme("MaxValue"), "euler_lagrange": _euler_lagrange,
    "asymptotic_expansion": lambda job, s: f"Asymptotic[{job.w(s['of'])}, {_x(job, s)} -> {job.w(s['at'])}, SeriesTermGoal -> {s['terms'] + 1 if '"oo"' in json.dumps(s['at']) else 2 * s['terms'] + 2}]",  # one more, because a constant beside a growing exponential counts as a term; at a number, powers with the coefficient 0 count too
    "asymptotic_inverse": lambda job, s: f"AsymptoticSolve[{job.w(s['of'])} == {_x(job, s, 'result')}, {_x(job, s)}, {_x(job, s, 'result')} -> {job.w(s['at'])}, SeriesTermGoal -> {s['terms']}]",
    "probability": _probability, "expectation": lambda job, s: _mean(job, s, job.w(s["of"])), "variance": _variance, "covariance": _covariance,
    "density": _of_distribution("PDF"), "mass": _of_distribution("PDF"), "distribution_function": _of_distribution("CDF"), "quantile": _of_distribution("Quantile"),
}

# ---------------------------------------------------------------- answers

DIVERGES = ("Integrate::idiv", "Sum::div", "Product::div", "NIntegrate::idiv")


class _WithFunctions(Reader):
    """f'[3] and Derivative[1, 0][f][x, y] as partial(f, [orders], places...)."""

    def read(self, e):
        if isinstance(e, list) and isinstance(e[0], list) and isinstance(e[0][0], list) and e[0][0][0] == "Derivative" and e[0][1] in self.names.back:
            return ["partial", self.names.back[e[0][1]], ["list", *e[0][0][1:]], *map(self.read, e[1:])]
        return super().read(e)


def _none(job, s, out):
    """Says the kernel that there is no value? It does so with Indeterminate, or with a message that the integral or sum diverges."""
    tree, head = out["tree"], out["tree"][0] if isinstance(out["tree"], list) else None
    if head == "survey$unchanged":
        return {"kind": "none", "why": f"unsolved: {job.names.restore(out['text'])}"[:300]}
    if tree == "Indeterminate":
        return {"kind": "none", "why": "the value does not exist (Indeterminate)"}
    if any(name in m for m in out["messages"] for name in DIVERGES) and (head in ("Integrate", "Sum", "Product", "Expectation") or tree in ("Undefined", "ComplexInfinity")):
        return {"kind": "none", "why": "does not converge, says a message"}
    return None


def _answer(job, s, out):
    none = _none(job, s, out)
    if none or not any(name.startswith("f") for name in job.names.back):
        return none
    return {"kind": "value", "value": _WithFunctions(job.names).read(out["tree"])}


def _converges(job, s, out):
    return {"kind": "truth", "value": out["tree"] == "True"} if out["tree"] in ("True", "False") else None


def _inverse(job, s, out):
    """The solution that AsymptoticSolve gives as the only one; several are left as they are."""
    tree = out["tree"]
    if tree[0] == "List" and len(tree) == 2 and tree[1][0] == "List" and tree[1][1][0] == "Rule":
        return {"kind": "value", "value": job.reader.read(tree[1][1][2])}
    return None


ANSWERS = {**{op: _answer for op in (*CALLS, "integrate", "limit", "sum", "compute", "simplify", "substitute")}, "converges": _converges, "asymptotic_inverse": _inverse}

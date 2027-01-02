"""Calculus with series, transforms, and residues, and probability.

A Fourier or Mellin transform is the integral that defines it, because Maxima has commands only for the Laplace transform.
Probability: the package distrib has the mean, the variance, the density, and so on of each distribution by name. An expected value of
another formula is the integral, or the sum, that defines it. There are no commands for the distribution of a formula.
"""
import re

from adapter_parts import MANUAL, free, unsolved
from area_files import NotOffered
from expressions import parse, walk

HEADS = {"legendre_p": "legendre_p", "hermite_h": "hermite", "chebyshev_t": "chebyshev_t", "chebyshev_u": "chebyshev_u", "rising_factorial": "pochhammer", "dirac_delta": "delta", "beta": "beta", "airy_ai_prime": "airy_dai", "airy_bi_prime": "airy_dbi"}
WRITE = {"laguerre_l": lambda w, a: f"gen_laguerre({w(a[0])}, {w(a[2])}, {w(a[1])})" if len(a) == 3 else f"laguerre({w(a[0])}, {w(a[1])})",
         "harmonic": lambda w, a: f"harmonic_number({w(a[0])})"}
READ = {"gen_laguerre": lambda r, a: ["laguerre_l", r(a[0]), r(a[2]), r(a[1])], "laguerre": lambda r, a: ["laguerre_l", *map(r, a)], "harmonic_number": lambda r, a: ["harmonic", r(a[0])],
        "kron_delta": lambda r, a: ["piecewise", ["list", 1, ["eq", r(a[0]), r(a[1])]], ["list", 0, ["const", "true"]]]}
DISTRIB = f"{MANUAL}: package distrib, where the distributions are known by name"


def series(job, s):
    """taylor to the last whole power below the order. In the other style one power more, which is then taken away: so a power such as 5/2
    isn't lost below 3."""
    f, x, at, n = job.w(s["of"]), job.name(s), job.w(s["at"]), s["order"]
    if at in ("inf", "minf") or job.style != "other":
        return f"taylor({f}, {x}, {at}, {n - 1})"
    return f"block([t_1: ratdisrep(taylor(subst({x} = h_1 + {job.p(s['at'])}, {f}), h_1, 0, {n}))], subst(h_1 = {x} - {job.p(s['at'])}, t_1 - coeff(expand(t_1), h_1, {n})*h_1^{n}))"


def series_several(job, s):
    return f"taylor({job.w(s['of'])}, {job.w(s['variables'])}, {job.w(s['at'])}, {s['order'] - 1})"


def inverse_series(job, s):
    job.load("revert")
    return f"subst({job.name(s, 'result')}, {job.name(s)}, revert2(ratdisrep(taylor({job.w(s['of'])}, {job.name(s)}, 0, {s['order'] - 1})), {job.name(s)}, {s['order'] - 1}))"


def expansion(job, s):
    """taylor with more and more powers, until there are as many terms as asked for. 0 is no term: then the powers so far were too few."""
    f, x, at, n = job.w(s["of"]), job.name(s), job.w(s["at"]), s["terms"]
    return f"block([t_1: 0], for n_1: 1 thru 12 while (if t_1 = 0 then 0 else if atom(t_1) or op(t_1) # \"+\" then 1 else length(t_1)) < {n} do t_1: expand(ratdisrep(taylor({f}, {x}, {at}, n_1))), t_1)"


def product(job, s):
    return f"block([simpproduct: true], product({job.w(s['of'])}, {job.name(s)}, {job.w(s['from'])}, {job.w(s['to'])}))"


def laplace(job, s):
    return f"laplace({job.w(s['of'])}, {job.name(s)}, {job.name(s, 'result')})"


def inverse_laplace(job, s):
    if "region" in s:
        raise NotOffered("two-sided inverse Laplace transforms", f"{MANUAL}, ilt")
    return f"{'pwilt' if job.style == 'other' else 'ilt'}({job.w(s['of'])}, {job.name(s)}, {job.name(s, 'result')})"


def fourier(job, s):
    return f"{job.p(parse(s['factor']))}*integrate({job.p(s['of'])}*exp({job.w(parse(s['kernel']))}), {job.name(s)}, minf, inf)"


def mellin(job, s):
    return f"integrate({job.p(s['of'])}*{job.name(s)}^({job.name(s, 'result')} - 1), {job.name(s)}, 0, inf)"


def z_transform(job, s):
    job.load("simplify_sum")
    return f"simplify_sum(sum({job.p(s['of'])}*{job.name(s, 'result')}^(-{job.name(s)}), {job.name(s)}, {s.get('from', 0)}, inf))"


def euler_lagrange(job, s):
    if "variables" in s:
        raise NotImplementedError("the Euler-Lagrange equation with several variables")
    job.load("optvar")
    x, v = job.name(s), job.names.there

    def bare(e):
        return e[1] if isinstance(e, list) and e[0] == "call" and e[1] in s["functions"] else [e[0], *map(bare, e[1:])] if isinstance(e, list) and e[0] not in ("const", "decimal") else e
    text = job.w(bare(s["of"])).replace("diff(", "'diff(")
    names = ", ".join(v[f] for f in s["functions"])
    return f"(depends([{names}], {x}), block([e_1: el({text}, [{names}], [{x}])], ev(ev(e_1), nouns)))"


def lagrange_equations(job, s, out):
    """Without the first integrals, which have a constant k[0], k[1], ..."""
    def called(e):
        if isinstance(e, list) and e[0] == "derivative" and e[1] in s["functions"] and e[2] == s["variable"]:
            return ["partial", e[1], ["list", e[3]], e[2]]
        return ["call", e, s["variable"]] if e in s["functions"] else [e[0], *map(called, e[1:])] if isinstance(e, list) and e[0] not in ("const", "decimal") else e
    found = [job.reader.read(e) for e in out["tree"][1:] if '"$K"' not in str(e).replace("'", '"') or '"Subscript"' not in str(e).replace("'", '"')]
    return {"kind": "value", "value": ["list", *map(called, found)]}


def residue(job, s):
    return f"residue({job.w(s['of'])}, {job.name(s)}, {'inf' if s['at'] in (['const', 'zoo'], ['const', 'oo']) else job.w(s['at'])})"


# ---------------------------------------------------------------- probability

NAMED = {  # the survey's distribution: (name in distrib, arguments, density, from, to, discrete)
    "normal": ("normal", "{0}, {1}", "%e^(-({x} - {0})^2/(2*{1}^2))/({1}*sqrt(2*%pi))", "minf", "inf", False),
    "uniform": ("continuous_uniform", "{0}, {1}", "1/({1} - {0})", "{0}", "{1}", False),
    "exponential": ("exp", "{0}", "{0}*%e^(-{0}*{x})", "0", "inf", False),
    "beta_distribution": ("beta", "{0}, {1}", "{x}^({0} - 1)*(1 - {x})^({1} - 1)/beta({0}, {1})", "0", "1", False),
    "cauchy": ("cauchy", "{0}, {1}", "{1}/(%pi*(({x} - {0})^2 + {1}^2))", "minf", "inf", False),
    "student_t": ("student_t", "{0}", None, "minf", "inf", False),
    "weibull": ("weibull", "{0}, {1}", "{0}/{1}*({x}/{1})^({0} - 1)*%e^(-({x}/{1})^{0})", "0", "inf", False),
    "poisson": ("poisson", "{0}", "%e^(-{0})*{0}^{x}/{x}!", "0", "inf", True),
    "binomial_distribution": ("binomial", "{0}, {1}", "binomial({0}, {x})*{1}^{x}*(1 - {1})^({0} - {x})", "0", "{0}", True),
    "geometric": (None, "{0}", "{0}*(1 - {0})^({x} - 1)", "1", "inf", True),
    "discrete_uniform": (None, "{0}, {1}", "1/({1} - {0} + 1)", "{0}", "{1}", True),
    "die": ("discrete_uniform", "{0}", "1/{0}", "1", "{0}", True),
}


def whole(job, s, f):
    """The expected value of a formula: one integral or sum for each variable, the last ones first, because they may depend on the others"""
    text = job.p(f)
    for name, d in reversed(s["random"]):
        x = job.names.there[name]
        if d[0] == "discrete":
            text = "(" + " + ".join(f"{job.p(p[2])}*subst({x} = {job.w(p[1])}, {text})" for p in d[1:]) + ")"
            continue
        if d[0] == "by_density":
            text = f"integrate(({text})*subst({job.w(d[2])} = {x}, {job.w(d[1])}), {x}, {job.w(d[3])}, {job.w(d[4])})"
            continue
        if d[0] not in NAMED or not NAMED[d[0]][2]:
            raise NotImplementedError(f"the distribution {d[0]} in a formula")
        _, _, density, low, high, discrete = NAMED[d[0]]
        fill = lambda t: t.format(*map(job.p, d[1:]), x=x)
        if discrete:
            job.load("simplify_sum")
            text = f"simplify_sum(sum(({text})*{fill(density)}, {x}, {fill(low)}, {fill(high)}))"
        else:
            text = f"integrate(({text})*{fill(density)}, {x}, {fill(low)}, {fill(high)})"
    return text


def by_name(job, s, function, *first):
    """A function of distrib, if the formula is one random variable with a distribution that the package knows"""
    d = dict(map(tuple, s["random"])).get(s["of"]) if isinstance(s["of"], str) else None
    if not d or d[0] not in NAMED or not NAMED[d[0]][0]:
        return None
    job.load("distrib")
    return f"{function}_{NAMED[d[0]][0]}({', '.join([*first, NAMED[d[0]][1].format(*map(job.w, d[1:]))])})"


def without_condition(s):
    if "given" in s:
        raise NotOffered("conditional probability", DISTRIB)


def expectation(job, s):
    without_condition(s)
    return by_name(job, s, "mean") or whole(job, s, s["of"])


def variance(job, s):
    without_condition(s)
    return by_name(job, s, "var") or f"{whole(job, s, ['power', s['of'], 2])} - {whole(job, s, s['of'])}^2"


def covariance(job, s):
    without_condition(s)
    a, b = s["of"][1:]
    return f"{whole(job, s, ['multiply', a, b])} - {whole(job, s, a)}*{whole(job, s, b)}"


def probability(job, s):
    """Of one variable between bounds, with its distribution function"""
    without_condition(s)
    names = [n for n, _ in s["random"]]
    parts = s["of"][1:] if s["of"][0] == "and" else [s["of"]]
    used = free(s["of"], names)
    if len(used) != 1:
        raise NotOffered("probabilities of events with several variables", DISTRIB)
    x, low, high = used.pop(), None, None
    d = dict(map(tuple, s["random"]))[x]
    if d[0] in NAMED and NAMED[d[0]][5]:
        if s["of"][0] == "eq" and s["of"][1] == x:
            return by_name(job, {**s, "of": x}, "pdf", job.w(s["of"][2]))
        raise NotImplementedError("probabilities of a discrete variable between bounds")
    for p in parts:
        if p[0] not in ("lt", "le", "gt", "ge") or x not in p[1:]:
            raise NotImplementedError("the probability of an event of this form")
        other = p[2] if p[1] == x else p[1]
        if free(other, names):
            raise NotImplementedError("the probability of an event of this form")
        if (p[0] in ("lt", "le")) == (p[1] == x):
            high = job.w(other)
        else:
            low = job.w(other)
    upper = by_name(job, {**s, "of": x}, "cdf", high) if high else "1"
    lower = by_name(job, {**s, "of": x}, "cdf", low) if low else None
    if upper is None or low and lower is None:
        raise NotOffered("the distribution function of this distribution", DISTRIB)
    return f"{upper} - ({lower})" if lower else upper


def about(function):
    """Density, distribution function, and quantiles"""
    def call(job, s):
        v = s["variable"]
        found = by_name(job, s, function, job.names.there[v] if v in job.names.there else job.w(parse(v)))
        if not found:
            raise NotOffered("the distribution of a formula with random variables", DISTRIB)
        return found
    return call


def absent(what, where=MANUAL):
    def refuse(job, s):
        raise NotOffered(what, where)
    return refuse


CALLS = {
    "series": series, "series_several": series_several, "inverse_series": inverse_series, "asymptotic_expansion": expansion, "product": product, "laplace_transform": laplace, "inverse_laplace_transform": inverse_laplace,
    "fourier_transform": fourier, "mellin_transform": mellin, "z_transform": z_transform, "euler_lagrange": euler_lagrange, "residue": residue,
    "expectation": expectation, "variance": variance, "covariance": covariance, "probability": probability, "density": about("pdf"), "mass": about("pdf"), "distribution_function": about("cdf"), "quantile": about("quantile"),
    "converges": absent("tests of convergence"), "limit_several": absent("limits with several variables", f"{MANUAL}, limit"), "contour_integral": absent("integrals around a circle"),
    "inverse_z_transform": absent("inverse Z-transforms"), "asymptotic_inverse": absent("asymptotic solutions of equations"), "asymptotic_solution": absent("asymptotic solutions of equations"),
}


def undone(*names):
    """The call itself comes back, as a noun."""
    def answer(job, s, out):
        tree = out["tree"]
        return unsolved(out["text"]) if isinstance(tree, list) and isinstance(tree[0], str) and tree[0].lower().lstrip("$%") in names else None
    return answer


def limit(job, s, out):
    """A limit that is left somewhere in the answer"""
    return unsolved(out["text"]) if any(isinstance(x, list) and x[:2] == ["opaque", "limit"] for x in walk(job.reader.read(out["tree"]))) else None


def no_terms(job, s, out):
    return unsolved("taylor finds no term up to the 12th power") if out["tree"] == 0 else None


def unknown_mean(job, s, out):
    """mean_cauchy(0, 1), for example, comes back as it is"""
    tree = out["tree"]
    return unsolved(out["text"]) if isinstance(tree, list) and isinstance(tree[0], str) and re.match(r"\$(mean|var)_", tree[0].lower()) else None


ANSWERS = {"expectation": unknown_mean, "variance": unknown_mean, "asymptotic_expansion": no_terms, "euler_lagrange": lagrange_equations, "inverse_laplace_transform": undone("ilt", "pwilt"), "laplace_transform": undone("laplace", "specint"), "residue": undone("residue"), "limit": limit}

"""Calculus with series, transforms, and so on. Probability isn't there: FriCAS's distributions are those of free probability."""
from adapter_parts import MANUAL
from area_files import NotOffered

HEADS = {"dirac_delta": "diracDelta"}


def series(job, s):
    """The terms below the order: for powers such as 5/2, approximate takes the largest power that is wanted, here a little less than the order."""
    at = s["at"]
    if at in (["const", "oo"], ["negate", ["const", "oo"]]):
        raise NotOffered("series at infinity", f"{MANUAL}ExpressionToUnivariatePowerSeries.html")
    return f"series({job.e(s['of'])}, {job.name(s)} = {job.w(at)})", {"all": f"approximate(R, {s['order']} - 1/100)"}


def product(job, s):
    if "oo" in str([s["from"], s["to"]]):
        raise NotOffered("infinite products", f"{MANUAL}FunctionSpaceSum.html")
    return f"product({job.e(s['of'])}, {job.name(s)} = {job.p(s['from'])}..{job.p(s['to'])})"


def laplace(job, s):
    return f"laplace({job.e(s['of'])}, {job.name(s)}, {job.name(s, 'result')})"


def inverse_laplace(job, s):
    if "region" in s:
        raise NotOffered("two-sided inverse Laplace transforms", f"{MANUAL}InverseLaplaceTransform.html")
    return f"inverseLaplace({job.e(s['of'])}, {job.name(s)}, {job.name(s, 'result')})"


def absent(what, where=MANUAL):
    def refuse(job, s):
        raise NotOffered(what, where)
    return refuse


RANDOM = absent("random variables", f"{MANUAL}Distribution.html")
CALLS = {
    "series": series, "asymptotic_expansion": absent("series at infinity", f"{MANUAL}ExpressionToUnivariatePowerSeries.html"), "product": product, "laplace_transform": laplace, "inverse_laplace_transform": inverse_laplace,
    "series_several": absent("series of expressions with several variables"), "inverse_series": absent("the inverse of a series of expressions"), "fourier_transform": absent("Fourier transforms"), "mellin_transform": absent("Mellin transforms"), "z_transform": absent("Z-transforms"),
    "inverse_z_transform": absent("inverse Z-transforms"), "euler_lagrange": absent("Euler-Lagrange equations"), "residue": absent("residues"), "contour_integral": absent("integrals around a circle"), "converges": absent("tests of convergence"),
    "limit_several": absent("limits with several variables"), "asymptotic_inverse": absent("asymptotic solutions of equations"), "asymptotic_solution": absent("asymptotic solutions of equations"),
    **{op: RANDOM for op in ("expectation", "variance", "covariance", "probability", "density", "mass", "distribution_function", "quantile")},
}

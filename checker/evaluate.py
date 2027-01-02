"""Numeric values of neutral trees with mpmath: independent of every system under test.

Branches are the principal ones of OpenMath ;
`arccot(x)` is arctan(1/x).
"""
import mpmath as mp
from expressions import walk

mp.mp.dps = 40


class Undefined(ArithmeticError):
    pass


class Unknown(ValueError):
    """A head without a numeric meaning here."""


def _heaviside(x, at_zero=mp.mpf(1) / 2):
    return mp.mpf(0) if x < 0 else mp.mpf(1) if x > 0 else at_zero


def _sign(x):
    return x / abs(x) if x != 0 else mp.mpf(0)


F = {
    "sqrt": mp.sqrt, "exp": mp.exp, "log": mp.log, "abs": abs, "sign": _sign, "re": mp.re, "im": mp.im,
    "conjugate": mp.conj, "arg": mp.arg, "floor": mp.floor, "ceiling": mp.ceil, "factorial": mp.factorial,
    "gamma": mp.gamma, "log_gamma": mp.loggamma, "erf": mp.erf, "erfc": mp.erfc, "erfi": mp.erfi, "Ei": mp.ei,
    "Si": mp.si, "Ci": mp.ci, "Shi": mp.shi, "Chi": mp.chi, "li": mp.li, "heaviside": _heaviside, "zeta": mp.zeta,
    "sin": mp.sin, "cos": mp.cos, "tan": mp.tan, "sec": mp.sec, "csc": mp.csc, "cot": mp.cot,
    "arcsin": mp.asin, "arccos": mp.acos, "arctan": mp.atan, "arccot": lambda x: mp.atan(1 / x) if x != 0 else mp.pi / 2,
    "sinh": mp.sinh, "cosh": mp.cosh, "tanh": mp.tanh, "sech": mp.sech, "csch": mp.csch, "coth": mp.coth,
    "arsinh": mp.asinh, "arcosh": mp.acosh, "artanh": mp.atanh, "binomial": mp.binomial,
    "lambert_w": lambda k, x: mp.lambertw(x, int(k)), "digamma": mp.digamma, "polygamma": lambda n, x: mp.psi(int(n), x),
    "polylog": mp.polylog, "gamma_upper": lambda s, x: gamma_upper(s, x), "gamma_lower": lambda s, x: mp.gammainc(s, 0, x),
    "bessel_j": mp.besselj, "bessel_y": mp.bessely, "bessel_i": mp.besseli, "bessel_k": mp.besselk,
    "min": min, "max": max, "fresnel_s": mp.fresnels, "fresnel_c": mp.fresnelc,
    "elliptic_k": mp.ellipk, "elliptic_e": mp.ellipe, "elliptic_f": mp.ellipf, "elliptic_e_incomplete": mp.ellipe, "jacobi_am": lambda u, m: amplitude(u, m),
    "hyper": lambda a, b, z: mp.hyper(a, b, z),
    "real_cbrt": lambda x: mp.sign(x) * mp.cbrt(abs(x)),
}
CONST = {"pi": mp.pi, "e": mp.e, "i": mp.mpc(0, 1), "oo": mp.inf, "euler_gamma": mp.euler, "true": True, "false": False}


def real(x):
    """Drop an imaginary part that is only rounding."""
    if isinstance(x, mp.mpc):
        if x.imag == 0 or abs(x.imag) <= mp.mpf(10) ** (-mp.mp.dps + 12) * (1 + abs(x.real)):
            return x.real
    return x


def amplitude(u, m):
    """The Jacobi amplitude am(u|m), the inverse of elliptic_f. For real u and m < 1 it grows without jumps."""
    sn, cn = mp.ellipfun("sn", u, m=m), mp.ellipfun("cn", u, m=m)
    if mp.im(u) or mp.im(m):
        return -mp.j * mp.log(cn + mp.j * sn)
    angle = mp.atan2(mp.re(sn), mp.re(cn))
    return angle + 2 * mp.pi * mp.floor((u + 2 * mp.ellipk(m)) / (4 * mp.ellipk(m))) if m < 1 else angle


def gamma_upper(s, x):
    """With s = 1/2, -1/2, -3/2, ... by the complementary error function: the general series can take minutes near x = 0."""
    steps = mp.mpf(1) / 2 - s
    if not x or not mp.isint(steps) or not 0 <= steps <= 10:
        return mp.gammainc(s, x)
    with mp.workdps(mp.mp.dps + 10 + int(abs(mp.log10(abs(x))) * (int(steps) + 1)) if abs(mp.log10(abs(x))) < 100 else mp.mp.dps):
        total, order = mp.sqrt(mp.pi) * mp.erfc(mp.sqrt(x)), mp.mpf(1) / 2
        for _ in range(int(steps)):
            order -= 1
            total = (total - x ** order * mp.exp(-x)) / order
    return +total


def same(x, y, tolerance=mp.mpf(10) ** -12):
    if mp.isinf(x) or mp.isinf(y):
        return x == y
    return abs(x - y) <= tolerance * (1 + abs(x) + abs(y))


def terms(e, env):
    """The size of the largest term of a sum: what is left after its terms cancel is small beside it."""
    if isinstance(e, list) and e[0] in ("add", "subtract", "negate"):
        return max(terms(x, env) for x in e[1:])
    return abs(value(e, env))


def equal(x, y, sizes):
    """Like `same`, but a number that is small by itself, such as a coefficient of 10^-14, isn't 0."""
    if mp.isinf(x) or mp.isinf(y):
        return x == y
    return abs(x - y) <= mp.mpf(10) ** -12 * min(1 + abs(x) + abs(y), max(sizes)) + mp.mpf(10) ** -30


def value(e, env):
    """The number (or truth value, or list) of `e`; env maps symbols to numbers and functions to callables."""
    if isinstance(e, int):
        return mp.mpf(e)
    if isinstance(e, str):
        if e not in env:
            raise Unknown(f"symbol {e}")
        return env[e]
    head, *a = e
    if head == "const":
        if a[0] not in CONST:
            raise Unknown(a[0])
        c = CONST[a[0]]
        return +c if a[0] in ("pi", "e", "euler_gamma") else c
    if head == "decimal":
        return mp.mpf(a[0])
    if head == "piecewise":
        for pair in a:
            if value(pair[2], env):
                return value(pair[1], env)
        raise Undefined("no branch")
    if head in ("and", "or"):
        return (all if head == "and" else any)(value(x, env) for x in a)
    if head == "not":
        return not value(a[0], env)
    if head == "opaque" and a[0] == "guard":
        if not value(a[2], env):
            raise Undefined("outside the condition")
        return value(a[1], env)
    if head == "opaque" and a[0] == "root":
        return roots(a[1][3], a[1][2], env)[a[2]]
    if head == "root_of":
        return roots(a[0], a[1], env)[a[2]]
    if head in ("derivative", "integral", "sum", "product", "limit", "at"):
        return binder(head, a, env)
    if head == "call":
        if a[0] not in env:
            raise Unknown(f"function {a[0]}")
        return env[a[0]](*(value(x, env) for x in a[1:]))
    if head == "list":
        return [value(x, env) for x in a]
    if head == "matrix":
        return mp.matrix([[value(x, env) for x in row[1:]] for row in a])
    v = [value(x, env) for x in a]
    try:
        if head == "add":
            r = mp.fsum(v) if not any(mp.isinf(x) for x in v) else sum(v)
        elif head == "multiply":
            r = mp.mpf(1)
            for x in v:
                r *= x
        elif head == "subtract":
            r = v[0] - v[1]
        elif head == "negate":
            r = -v[0]
        elif head == "divide":
            r = v[0] / v[1]
        elif head == "power":
            if v[0] == 0 and mp.re(v[1]) < 0:
                raise Undefined("0 to a negative power")
            r = mp.power(v[0], v[1])
        elif head in ("eq", "ne"):
            return equal(v[0], v[1], [terms(x, env) for x in a]) == (head == "eq")
        elif head in ("lt", "le", "gt", "ge"):
            x, y = real(v[0]), real(v[1])
            if isinstance(x, mp.mpc) or isinstance(y, mp.mpc):
                raise Undefined("order of complex numbers")
            return {"lt": x < y, "le": x <= y, "gt": x > y, "ge": x >= y}[head]
        elif head in F:
            r = F[head](*(x if isinstance(x, list) else real(x) for x in v))
        else:
            raise Unknown(f"head {head} {a[0] if head == 'opaque' else ''}")
    except (ZeroDivisionError, OverflowError) as error:
        raise Undefined(str(error)) from None
    except ValueError as error:
        if isinstance(error, Unknown):
            raise
        raise Undefined(str(error)) from None
    if mp.isnan(r):
        raise Undefined("nan")
    return real(r)


def roots(body, x, env):
    """All roots of a polynomial, real ones first. Which root an index means differs between
    systems, so only complete sets of roots are compared."""
    found = []
    c = [real(v) for v in mp.taylor(lambda t: value(body, {**env, x: t}), 0, 12)]
    while abs(c[-1]) < mp.mpf(10) ** -15:
        c.pop()
    found = [real(r) for r in mp.polyroots(c[::-1], maxsteps=200, extraprec=200)]
    return sorted(found, key=lambda r: (isinstance(r, mp.mpc), round(mp.re(r) * 10**12), abs(round(mp.im(r) * 10**12)), mp.im(r)))


def binder(head, a, env):
    def body(x):
        return value(a[0], {**env, a[1]: x})
    if head == "at":
        return body(value(a[2], env))
    if head == "derivative":
        return mp.diff(body, env[a[1]], a[2])
    if head == "integral" and len(a) == 4:
        low, high, mark = value(a[2], env), value(a[3], env), "(in an integral)"
        if mark in env:  # one rule for an inner integral, because many of them would take too long
            return mp.quad(body, [low, high])
        return area(lambda x: value(a[0], {**env, mark: True, a[1]: x}), low, high)
    if head in ("sum", "product"):
        low, high = value(a[2], env), value(a[3], env)
        if mp.isinf(high):
            return mp.nsum(body, [int(low), mp.inf])
        r = mp.mpf(0 if head == "sum" else 1)
        for k in range(int(low), int(high) + 1):
            r = r + body(mp.mpf(k)) if head == "sum" else r * body(mp.mpf(k))
        return r
    raise Unknown(head)


def area(f, low, high, depth=7):
    """The integral. Where the function has a corner, as sqrt(1 - cos(t)) has at 2 pi, one rule for the whole range is wrong in the fifth
    digit, so the range is cut in halves until the two parts can be trusted. Without a trusted number there is none."""
    total, error = mp.quad(f, [low, high], error=True)
    if mp.isinf(low) or mp.isinf(high) or error <= mp.mpf(10) ** -14 * (1 + abs(total)):
        return total
    if not depth:
        if error > mp.mpf(10) ** -10 * (1 + abs(total)):
            raise Undefined("the integral has no reliable number")
        return total
    middle = (low + high) / 2
    return area(f, low, middle, depth - 1) + area(f, middle, high, depth - 1)


def symbols(e, bound=()):
    """Free symbols of `e`."""
    if isinstance(e, str):
        return set() if e in bound else {e}
    if isinstance(e, int) or e[0] in ("const", "decimal", "ref"):
        return set()
    if e[0] in ("derivative", "integral", "sum", "product", "limit", "at", "root_of"):
        inner = (*bound, e[2])
        out = symbols(e[1], inner)
        if e[0] == "derivative" or (e[0] == "integral" and len(e) == 3):
            out |= symbols(e[2], bound)
        for x in e[3:]:
            out |= symbols(x, bound)
        return out
    if e[0] == "call":
        return set().union(*(symbols(x, bound) for x in e[2:]))
    if e[0] == "opaque":
        return set().union(*(symbols(x, bound) for x in e[2:]))
    return set().union(*(symbols(x, bound) for x in e[1:])) if len(e) > 1 else set()

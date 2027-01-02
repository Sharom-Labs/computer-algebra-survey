"""Functions of whole numbers, and checks of answers that are whole numbers.

exact              the value, to the last digit; `any_order`: the order of a list doesn't matter
integer_factors    a product of primes
integer_solutions  `known`: all solutions, or some of them if `infinite`; `reach`: how far the parameters of a family are tried
residues           solutions modulo `modulus`, compared with all residues
"""
import itertools
import math
from fractions import Fraction

import mpmath as mp
from check import Excluded, answered, found, same, tree
from evaluate import Undefined, Unknown, real, symbols, value
from exact import WHOLE, exact
from expressions import show


def _prime(n):
    if n < 2:
        return False
    small = (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41)
    for p in small:
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d, s = d // 2, s + 1
    for a in small:  # a proof up to 3.3e24; beyond, a composite number could be built that passes, but ours are known primes
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def _factors(n):
    """{prime: exponent}, by trial division and Pollard's rho."""
    out, todo = {}, [abs(n)]
    while todo:
        m = todo.pop()
        if m == 1:
            continue
        if _prime(m):
            out[m] = out.get(m, 0) + 1
            continue
        d = next((p for p in range(2, 2000) if m % p == 0), None)
        c = 1
        while d is None or d == m:
            x = y = 2
            d, c = 1, c + 1
            while d == 1:
                x = (x * x + c) % m
                y = (y * y + c) % m
                y = (y * y + c) % m
                d = math.gcd(x - y, m)
        todo += [d, m // d]
    return out


def _totient(n):
    for p in _factors(n):
        n = n // p * (p - 1)
    return n


def _sigma(k, n):
    return math.prod(sum(p ** (k * j) for j in range(e + 1)) for p, e in _factors(n).items())


def _next_prime(n):
    n += 1
    while not _prime(n):
        n += 1
    return n


def _prime_count(n):
    sieve = bytearray([1]) * (n + 1)
    sieve[:2] = b"\0\0"[: n + 1]
    for p in range(2, math.isqrt(n) + 1):
        if sieve[p]:
            sieve[p * p::p] = bytes(len(range(p * p, n + 1, p)))
    return sum(sieve)


def _order(a, n):
    if math.gcd(a, n) != 1:
        raise Undefined("not coprime")
    k = _totient(n)
    for p in _factors(k):
        while k % p == 0 and pow(a, k // p, n) == 1 % n:
            k //= p
    return k


def _inverse(a, n):
    if math.gcd(a, n) != 1:
        raise Undefined(f"{a} has no inverse modulo {n}")
    return pow(a, -1, n)


def _jacobi(a, n):
    a, sign = a % n, 1
    while a:
        while a % 2 == 0:
            a //= 2
            sign = -sign if n % 8 in (3, 5) else sign
        a, n = n, a
        sign = -sign if a % 4 == n % 4 == 3 else sign
        a %= n
    return sign if n == 1 else 0


def _table(n, k, step):
    row = [1]
    for m in range(1, n + 1):
        row = [step(m, j, row) for j in range(m + 1)]
    return row[k] if 0 <= k <= n else 0


def _stirling2(n, k):
    return _table(n, k, lambda m, j, r: (j * r[j] if j < len(r) else 0) + (r[j - 1] if j else 0))


def _stirling1(n, k):
    return _table(n, k, lambda m, j, r: -(m - 1) * (r[j] if j < len(r) else 0) + (r[j - 1] if j else 0))


def _partitions(n):
    row = [1] + [0] * n
    for k in range(1, n + 1):
        for m in range(k, n + 1):
            row[m] += row[m - k]
    return row[n]


def _fibonacci(n):
    a, b = 0, 1
    for _ in range(abs(n)):
        a, b = b, a + b
    return a if n >= 0 or n % 2 else -a


INT = {
    "gcd": (2, None, math.gcd), "lcm": (2, None, math.lcm), "mod": (2, 2, lambda a, n: a % n),
    "power_mod": (3, 3, lambda a, b, n: pow(a, b, n) if b >= 0 else pow(_inverse(a, n), -b, n)), "inverse_mod": (2, 2, _inverse),
    "totient": (1, 1, _totient), "divisor_sum": (2, 2, _sigma), "is_prime": (1, 1, _prime), "next_prime": (1, 1, _next_prime),
    "prime_count": (1, 1, _prime_count), "multiplicative_order": (2, 2, _order), "jacobi_symbol": (2, 2, _jacobi),
    "fibonacci": (1, 1, _fibonacci), "catalan_number": (1, 1, lambda n: math.comb(2 * n, n) // (n + 1)),
    "stirling2": (2, 2, _stirling2), "stirling1": (2, 2, _stirling1), "partition_count": (1, 1, _partitions),
    "bell_number": (1, 1, lambda n: sum(_stirling2(n, k) for k in range(n + 1))),
}


def whole(x):
    x = real(x)
    if isinstance(x, mp.mpc) or x != mp.floor(x):
        raise Undefined("not an integer")
    return int(x)


def _wrap(f):
    def g(*a):
        r = f(*map(whole, a))
        return r if isinstance(r, bool) else mp.mpf(r)
    return g
HEADS = {name: (low, high, _wrap(f)) for name, (low, high, f) in INT.items()}
WHOLE.update({name: f for name, (_, _, f) in INT.items()})


def _exact(problem, check, goal, answer, points):
    """Equal as whole numbers, fractions, and lists of them, whatever their size; `any_order` ignores the order of the outer list."""
    got = [exact(x) for x in answer["values"]] if answer["kind"] == "values" else answer["value"] if answer["kind"] == "truth" else exact(answer["value"])
    want = exact(tree(check["value"]))
    if check.get("any_order") and isinstance(got, list) and isinstance(want, list):
        got, want = sorted(got, key=str), sorted(want, key=str)
        if got != want and all(x in want for x in got) and len(got) < len(want):
            return found("yes", "some missing", complete_why=f"missing: {next(x for x in want if x not in got)}")
    if type(got) is bool and type(want) is not bool or got != want:
        return found("no", correct_why=f"{str(got)[:120]}, but {str(want)[:120]} is right")
    return found("yes", "every result", "none needed")


def _factor_integer(problem, check, goal, answer, points):
    """A product of prime powers, or a list of [prime, exponent]."""
    def flat(e, k=1):
        if isinstance(e, int):
            return [(e, k)]
        if e[0] == "multiply":
            return [x for y in e[1:] for x in flat(y, k)]
        if e[0] == "negate":
            return [(-1, 1), *flat(e[1], k)]
        if e[0] == "power" and isinstance(e[2], int):
            return flat(e[1], k * e[2])
        raise Unknown(show(e)[:80])
    v = answer["value"]
    parts = [tuple(x) for x in exact(v)] if isinstance(v, list) and v[0] in ("list", "matrix") else flat(v)
    want = exact(goal["of"])
    if math.prod(p**k for p, k in parts) != want:
        return found("no", correct_why="the product is another number")
    for p, _ in parts:
        if abs(p) != 1 and not _prime(abs(p)):
            return found("yes", "some missing", complete_why=f"{p} isn't a prime")
    return found("yes", "every result", "none needed")


def _integer(e, env):
    try:
        r = exact(e, env)
        if isinstance(r, Fraction):
            raise ValueError(f"{r} isn't an integer")
        return r
    except Unknown:
        x = real(answered(lambda: value(e, {k: mp.mpf(v) for k, v in env.items()})))
        if isinstance(x, mp.mpc) or abs(x - mp.nint(x)) > mp.mpf(10) ** -15 * (1 + abs(x)):
            raise ValueError(f"{mp.nstr(x, 8)} isn't an integer") from None
        return int(mp.nint(x))


def _solves_as_fractions(row, unknowns, env, equations):
    """Only the kind of number is wrong: the equations hold."""
    try:
        s = {u: answered(lambda: value(row[u], {k: mp.mpf(v) for k, v in env.items()})) for u in unknowns}
        return all(same(value(e[1], s), value(e[2], s), 1e-15) for e in equations)
    except (Undefined, Unknown, ZeroDivisionError):
        return False


def _integer_solutions(problem, check, goal, answer, points):
    """`known`: all solutions, or some of them if `infinite`; then each must be a member of a family that the answer gives."""
    unknowns, claims = goal["unknowns"][1:], [*goal["equations"][1:], *problem.get("assume", [])]
    known = [tuple(exact(tree(k[u])) for u in unknowns) for k in check["known"]]
    signs = {"positive": lambda x: x > 0, "negative": lambda x: x < 0, "nonnegative": lambda x: x >= 0, "nonzero": lambda x: x != 0}
    got, rows, unstated = set(), [], ""
    for c in answer["cases"]:
        rows += [(s, ()) for s in c.get("solutions", [])] + [(f["element"], tuple(f["parameters"])) for f in c.get("families", [])]
    for row, names in rows:
        free = tuple(names) or tuple(sorted(set().union(*(symbols(row[u]) for u in unknowns))))  # an unknown left free is a parameter
        reach = check.get("reach", {0: 0, 1: 200, 2: 25, 3: 8}.get(len(free), 3))
        for p in itertools.product(range(-reach, reach + 1), repeat=len(free)):
            env = dict(zip(free, p))
            try:
                s = {u: _integer(row[u], env) for u in unknowns}
            except Excluded:
                continue
            except (ValueError, OverflowError) as error:
                if free and not names and _solves_as_fractions(row, unknowns, env, goal["equations"][1:]):
                    unstated = unstated or f"{error}, and the answer doesn't say for which parameter values it is allowed"
                    continue
                return found("no", "not known", correct_why=str(error))
            text = ", ".join(f"{u} = {x}" for u, x in s.items())
            allowed = True
            for u, x in s.items():
                d = problem["symbols"][u]
                if "sign" in d and not signs[d["sign"]](x) or d["domain"] == "natural" and x < 0:
                    if free and all(exact(c, s) for c in goal["equations"][1:]):  # also in a family over the whole numbers: its sign isn't stated
                        unstated = unstated or f"{text[:200]} is outside the allowed numbers, and the answer doesn't say for which parameter values it is allowed"
                        allowed = False
                        break
                    return found("no", "not known", correct_why=f"{text[:200]} is outside the allowed numbers")
            if not allowed:
                continue
            if not all(exact(c, s) for c in claims):
                if free and all(exact(c, s) for c in goal["equations"][1:]):  # only an assumption fails
                    unstated = unstated or f"{text[:200]} breaks an assumption, and the answer doesn't say for which parameter values it holds"
                    continue
                return found("no", "not known", correct_why=f"{text[:200]} is not a solution")
            got.add(tuple(s.values()))
    if unstated and not got:
        return found("no", "not known", correct_why=unstated)
    missing = next((k for k in known if k not in got), None)
    if missing is not None:
        text = ", ".join(f"{u} = {x}" for u, x in zip(unknowns, missing))
        if not got:
            return found("no", "not known", correct_why=f"says that there is no solution, but {text} is one")
        return found("yes", "some missing", "dropped" if unstated else "not applicable", complete_why=f"missing: {text}", conditions_why=unstated)
    if not check.get("infinite") and got - set(known):
        raise Unknown("more solutions than we know")
    return found("yes", "every result", "dropped" if unstated else "none needed", conditions_why=unstated)


def _residues(problem, check, goal, answer, points):
    """Solutions modulo `modulus`, compared with all residues tried one by one (or with `known`)."""
    m, unknowns, equations = goal["modulus"], goal["unknowns"][1:], goal["equations"][1:]
    solves = lambda r: all(eval_mod(e[1], dict(zip(unknowns, r)), m) == eval_mod(e[2], dict(zip(unknowns, r)), m) for e in equations)
    want = {tuple(exact(tree(k[u])) % m for u in unknowns) for k in check["known"]} if "known" in check else {r for r in itertools.product(range(m), repeat=len(unknowns)) if solves(r)}
    got = set()
    for c in answer["cases"]:
        for row, names in [(s, ()) for s in c.get("solutions", [])] + [(f["element"], tuple(f["parameters"])) for f in c.get("families", [])]:
            free = tuple(names) or tuple(sorted(set().union(*(symbols(row[u]) for u in unknowns))))
            for p in itertools.product(range(m if free else 1), repeat=len(free)):
                got.add(tuple(eval_mod(row[u], dict(zip(free, p)), m) for u in unknowns))
    for r in got:
        if not solves(r):
            return found("no", "not known", correct_why=f"{list(r)} doesn't solve it modulo {m}")
    if want - got:
        return found("yes" if got else "no", "some missing", correct_why="" if got else f"{list(min(want))} is a solution", complete_why=f"missing: {list(min(want - got))}")
    return found("yes", "every result", "none needed")


def eval_mod(e, env, m):
    if isinstance(e, int):
        return e % m
    if isinstance(e, str):
        return env[e] % m
    head, *a = e
    if head == "power" and isinstance(a[1], int) and a[1] >= 0:
        return pow(eval_mod(a[0], env, m), a[1], m)
    v = [eval_mod(x, env, m) for x in a]
    if head in ("add", "multiply"):
        return (sum(v) if head == "add" else math.prod(v)) % m
    if head == "subtract":
        return (v[0] - v[1]) % m
    if head == "negate":
        return -v[0] % m
    if head == "divide":
        return v[0] * _inverse(v[1], m) % m
    raise Unknown(f"{head} modulo {m}")


METHODS = {"exact": _exact, "integer_factors": _factor_integer, "integer_solutions": _integer_solutions, "residues": _residues}

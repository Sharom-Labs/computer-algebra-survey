"""Exact values of trees that hold only whole numbers, fractions, and truth values, of any size. evaluate.py rounds to 40 digits,
and two numbers that agree in 12 digits count as the same there; a whole number with a wrong last digit would pass."""
import math
import operator
from fractions import Fraction

from evaluate import Undefined, Unknown
from expressions import show

WHOLE = {}  # further functions of whole numbers, from checker/kinds: name -> function
RELATION = {"eq": operator.eq, "ne": operator.ne, "lt": operator.lt, "le": operator.le, "gt": operator.gt, "ge": operator.ge}
LARGEST_POWER, LONGEST_SUM = 10**5, 10**5


def plain(x):
    return int(x) if isinstance(x, Fraction) and x.denominator == 1 else x


def exact(e, env={}):
    """The exact value, or a list of them. Unknown if the tree holds anything else."""
    unknown = lambda: Unknown(f"no exact value for {show(e)[:60]}")
    if isinstance(e, int):
        return e
    if isinstance(e, str):
        if e not in env:
            raise Unknown(f"symbol {e}")
        return env[e]
    head, *a = e
    if head == "const" and a[0] in ("true", "false"):
        return a[0] == "true"
    if head in ("sum", "product") and len(a) == 4:
        low, high = exact(a[2], env), exact(a[3], env)
        if not isinstance(low, int) or not isinstance(high, int) or high - low > LONGEST_SUM:
            raise unknown()
        r = [exact(a[0], {**env, a[1]: k}) for k in range(low, high + 1)]
        return plain(sum(r) if head == "sum" else math.prod(r))
    if head in ("const", "decimal", "opaque", "ref", "call", "integral", "limit", "derivative", "at", "root_of", "piecewise"):
        raise unknown()
    v = [exact(x, env) for x in a]
    if head in ("list", "matrix"):
        return v
    if head in ("and", "or"):
        return (all if head == "and" else any)(v)
    if head == "not":
        return not v[0]
    if head in RELATION:
        return RELATION[head](*v)
    if any(isinstance(x, list) for x in v):
        raise unknown()
    if head in ("add", "multiply"):
        return plain(sum(v) if head == "add" else math.prod(v))
    if head == "subtract":
        return plain(v[0] - v[1])
    if head == "negate":
        return -v[0]
    if head == "divide":
        if not v[1]:
            raise Undefined("division by zero")
        return plain(Fraction(v[0]) / v[1])
    if head == "power" and isinstance(v[1], int) and abs(v[1]) <= LARGEST_POWER:
        if not v[0] and v[1] < 0:
            raise Undefined("0 to a negative power")
        return plain(Fraction(v[0]) ** v[1])
    if head == "factorial" and isinstance(v[0], int) and 0 <= v[0] <= LARGEST_POWER:
        return math.factorial(v[0])
    if head == "binomial" and all(isinstance(x, int) for x in v) and v[0] >= 0:
        return math.comb(v[0], v[1]) if v[1] >= 0 else 0
    if head in ("floor", "ceiling"):
        return math.floor(v[0]) if head == "floor" else math.ceil(v[0])
    if head == "abs":
        return abs(v[0])
    if head in WHOLE and all(isinstance(x, int) for x in v):
        return WHOLE[head](*v)
    raise unknown()

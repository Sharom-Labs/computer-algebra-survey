"""Groups answers that failed their check, so that one look can settle many. This only sorts: nothing is judged here."""
import re

from expressions import HEADS, heads

COMMON = {"add", "subtract", "multiply", "divide", "power", "negate", "sqrt", "const", "decimal", "eq", "and", "or", "not", "lt", "le", "gt", "ge", "ne", "list"}
NUMBER = r"\(?[-+]?(?:inf|nan|\d[\d.]*(?:e[-+]?\d+)?)(?: ?[-+] ?\d[\d.]*(?:e[-+]?\d+)?j\))?"


def relation(given, right):
    """How the two numbers of a failed comparison are related: a mistake of one kind often gives one factor."""
    try:
        g, r = (complex(x.replace(" ", "")) for x in (given, right))
    except ValueError:
        return "another kind of value"
    if g == 0:
        return "0 instead of a number"
    if r == 0:
        return "a number instead of 0"
    if g != g or abs(g) == float("inf"):
        return "infinite or undefined"
    q = g / r
    for text, factor in (("the wrong sign", -1), ("a factor of 2", 2), ("a factor of 1/2", 0.5), ("a factor of i", 1j), ("a factor of -i", -1j), ("a factor of pi", 3.141592653589793), ("a factor of 1/pi", 0.3183098861837907)):
        if abs(q - factor) < 1e-6:
            return text
    if abs(g - r.conjugate()) < 1e-6 * abs(r):
        return "the conjugate"
    if abs(abs(q) - 1) < 1e-6:
        return "the right size in another direction"
    if abs(g.real - r.real) < 1e-6 * abs(r) or abs(g.imag - r.imag) < 1e-6 * abs(r):
        return "the real or the imaginary part is right"
    return "another number"


def kind_of_failure(why):
    why = why.removeprefix("not confirmed by hand yet: ")
    if m := re.search(rf"({NUMBER}), but ({NUMBER}) is right", why):
        return relation(m[1], m[2])
    for text in ("is not a solution", "is left out", "says that there is no solution", "but no such value exists", "does not converge", "does not satisfy", "doesn't satisfy", "doesn't compile", "digits asked", "crosses the", "instead of a number", "times the last term", "said false", "said true"):
        if text in why:
            return text
    return re.sub(r"\[.*?\]|\d[\d.e+-]*", "#", why)[:60]


def cause(problem, way, r):
    """(what was asked, how it failed, which functions the answer has that the question doesn't)"""
    step = way["steps"][-1]
    asked = set().union(*(heads(v) for s in way["steps"] for v in s.values() if isinstance(v, list) and v and isinstance(v[0], str) and v[0] in HEADS))
    last = r["raw"]["steps"][-1] if r["raw"]["steps"] else {}
    found = set()

    def walk(x):
        if isinstance(x, list):
            if x and isinstance(x[0], str) and x[0] in HEADS:
                found.add(x[0])
            any(map(walk, x))
        elif isinstance(x, dict):
            any(map(walk, x.values()))
    walk({k: v for k, v in last.items() if k in ("value", "values", "cases")})
    new = sorted(found - asked - COMMON)
    return step["operation"], kind_of_failure(r["notes"].get("correct_why", "")), "with " + ", ".join(new[:4]) if new else "nothing new in the answer"

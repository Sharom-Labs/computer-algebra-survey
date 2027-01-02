"""What several systems need for their solutions.

possible: for a system that solves equations in complex numbers and can't be told that an unknown is real or positive: which of its
solutions the question means. Only solutions in numbers are judged here; one with a symbol always stays.
unnamed: x = -c - 1, y = c, with a new constant c for any number, is x = -y - 1, and y is free."""
import evaluate

NOTE = "{} solves in complex numbers, and can't be told what the unknowns are; the solutions that the question excludes are left out here"


def excluded(value, domain):
    """Is this number outside of what the problem says about the unknown?"""
    try:
        z = complex(evaluate.value(value, {}))
    except Exception:
        return False
    near, sign = 1e-12 * max(1, abs(z)), domain.get("sign")
    if domain["domain"] == "real" and abs(z.imag) > near:
        return True
    return sign == "positive" and z.real <= near or sign == "nonnegative" and z.real < -near or sign == "negative" and z.real >= -near or sign == "nonzero" and abs(z) <= near


def possible(solutions, symbols, system):
    """(the solutions that the question means, the claims to add to the answer)"""
    kept = [x for x in solutions if not any(u in symbols and excluded(v, symbols[u]) for u, v in x.items())]
    return kept, {"claims": [NOTE.format(system)]} if len(kept) < len(solutions) else {}


def put(e, old, new):
    return new if e == old else [e[0], *(put(x, old, new) for x in e[1:])] if isinstance(e, list) else e


def unnamed(values, constants):
    for c in constants:
        for u, v in values.items():
            if v == c:
                values = {k: put(x, c, u) for k, x in values.items()}
                break
    return values

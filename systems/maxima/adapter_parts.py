"""What the adapter and its areas share."""
from expressions import walk

MANUAL = "https://maxima.sourceforge.io/docs/manual/maxima_toc.html"
NONE = {"kind": "none"}


def free(e, names):
    """The names that occur in an expression"""
    return {x for x in walk(e) if isinstance(x, str) and x in names}


def unsolved(shown):
    return {**NONE, "why": f"unsolved: {shown[:200]}"}

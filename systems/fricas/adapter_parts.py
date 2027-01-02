"""What the adapter and its areas share."""
from convert import MANUAL  # noqa: F401
from expressions import walk

NONE = {"kind": "none"}


def free(e, names):
    """The names that occur in an expression"""
    return {x for x in walk(e) if isinstance(x, str) and x in names}


def unsolved(shown):
    return {**NONE, "why": f"unsolved: {shown[:200]}"}


def value(job, out, key="all"):
    """An answer that is one expression, or None if FriCAS couldn't give it"""
    got = out["parts"].get(key)
    return None if got is None else job.reader.read(got)

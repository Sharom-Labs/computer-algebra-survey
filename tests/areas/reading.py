"""Verin writes the condition of a value after two spaces, also when the value ends with a power."""
from expressions import Unreadable, parse


def faults():
    out = []
    for text in ("x  (x ≠ 0)", "2·x²  (x ≠ 0)", "(x + 1)/x⁻²  (x ≠ 0)", "sin(x)²  (x ≠ 0)"):
        try:
            tree = str(parse(text, (), "verin"))
        except Unreadable as error:
            tree = str(error)
        if "guard" not in tree:
            out.append(f"{text} is read as {tree}")
    return out

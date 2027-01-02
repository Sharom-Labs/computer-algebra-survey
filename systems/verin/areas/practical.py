"""Practical features with Verin: digits by `numeric`, with its guaranteed bounds, and Ctrl-C to a session of its own (session.py).
Functions for arrays, source code, plots, and proofs for a proof checker aren't offered by this version."""
import re
import sys

import session
import verin as V
from area_files import NotOffered
from described import described

sys.set_int_max_str_digits(0)


def evaluate(system, step, results):
    x, out, r = system.build(step["of"], results), [], None
    for n in step["digits"]:
        try:
            r = x.numeric(digits=n)
            bounds = re.fullmatch(r"Interval\((-?[\d/]+), (-?[\d/]+), .*", str(r.enclosure)) if isinstance(r, V.Approximation) else None
            out.append({"asked": n, "low": bounds[1], "high": bounds[2]} if bounds else {"asked": n, "why": f"no bounds: {r}"[:150]})
        except V.VerinError as error:
            out.append({"asked": n, "why": f"{type(error).__name__}: {error}"[:150]})
    return r, {**described({"kind": "digits", "results": out}), "shown": str(r)}


def interrupt(system, step, results):
    return None, described(session.interrupt(system, step))


def not_offered(what):
    def call(system, step, results):
        raise NotOffered(what, "no such name in the package at this commit")
    return call


OPERATIONS = {"evaluate": evaluate, "interrupt": interrupt, "compile_function": not_offered("functions for arrays of numbers"), "generate_code": not_offered("source code in other languages"),
              "plot": not_offered("plots"), "prove": not_offered("proofs for a proof checker"), "list_permutations": not_offered("lists of permutations")}

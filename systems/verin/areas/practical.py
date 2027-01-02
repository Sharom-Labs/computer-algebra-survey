"""Practical features with Verin: digits by `numeric`, with its guaranteed bounds, and Ctrl-C to a session of its own (session.py).
Proofs: `settings(recording=True, minimum_evidence="lean_certified")` and `recording.certify`, for which Lean checks the answer. They need
Lean and Verin's built Lean project, which VERIN_LEAN_PROJECT names.
Functions for arrays, source code, and plots aren't offered by this version."""
import os
import re
import sys

import session
import verin as V
from area_files import NotOffered
from code_sandbox import HOME
from described import described
from expressions import show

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


def proved_by_lean(system, operation):
    """The answer and its certificate. Without a proof that Lean accepts for the whole answer, Verin raises InsufficientEvidence."""
    with V.settings(recording=True, minimum_evidence="lean_certified") as scope:
        raw = operation()
        certificate, level = scope.recording.certify(raw)
    if level != "lean_certified":
        raise V.errors.InsufficientEvidence(f"reached {level}")
    return raw, certificate


def prove(system, step, results):
    if "VERIN_LEAN_PROJECT" not in os.environ:
        raise NotImplementedError("proofs with Verin where Lean isn't set up (VERIN_LEAN_PROJECT)")
    os.environ["PATH"] += f":{HOME}/.elan/bin"
    os.environ.setdefault("ELAN_HOME", f"{HOME}/.elan")
    for name, d in system.declared.items():
        if d["domain"] == "complex":  # the usual way: a symbol without a domain is complex
            system.symbols[name] = V.Symbol(str(system.symbols[name]) + "s")
            system.back[str(system.symbols[name])] = name
    asked, b = step["statement"], lambda e: system.build(e, results)
    try:
        if "equations" in asked:
            equation, x = asked["equations"][0], asked["unknowns"][0]
            difference = b(equation[1]) if equation[2] == 0 else b(equation[1]) - b(equation[2])
            raw, certificate = proved_by_lean(system, lambda: difference.solve(system.symbols[x]))
            if certificate.payload[0] != difference or certificate.payload[2] != raw:
                raise V.errors.InsufficientEvidence("the certificate is about something else")
            says = solved(system, equation, x, raw)
        else:
            says = asked["says"]
            raw, certificate = proved_by_lean(system, lambda: attempt(system, says, b))
            if says[0] == "has_limit" and certificate.kind == "limit" and tuple(certificate.payload)[:3] == (b(says[1]), system.symbols[says[2]], b(says[3])) and certificate.payload[4] == raw:
                says = [*says[:4], system.read(str(raw))]
            elif says[0] != "eq" or str(raw) != "0":  # an identity counts if the difference of its sides is proved to be 0
                raise V.errors.InsufficientEvidence(f"{raw} doesn't decide the claim")
    except V.VerinError as error:
        return None, {"kind": "none", "why": f"can't decide: {type(error).__name__}: {error}"[:300]}
    given = [["ne", name, 0] for name, d in system.declared.items() if d.get("sign") == "nonzero"]
    return raw, {"shown": f"Lean accepts: {show(says)}", "kind": "proof", "prover": "Lean 4", "accepted": True, "assumes": ["propext", "Classical.choice", "Quot.sound"],  # Verin refuses any other axiom in Lean's report
                           "claim": {"for": {name: {"domain": d["domain"]} for name, d in system.declared.items()}, "given": given, "says": says}}


def attempt(system, says, b):
    if says[0] == "eq":
        return (b(says[1]) - b(says[2])).simplify()
    if says[0] == "has_derivative":
        return b(says[3]).integrate(system.symbols[says[2]])
    if says[0] == "has_integral":
        return b(says[1]).integrate(system.symbols[says[2]], over=(b(says[3]), b(says[4])))
    if says[0] == "has_limit":
        return system.run({"operation": "limit", "of": says[1], "variable": says[2], "to": says[3]}, {})[0]
    return b(says).simplify()


def solved(system, equation, x, raw):
    """"The equation holds exactly for these values", for the cases that the declared signs leave."""
    answer = system.solutions(raw, [x])[1]
    nonzero, parts = {name for name, d in system.declared.items() if d.get("sign") == "nonzero"}, []
    for case in answer["cases"]:
        region = case["condition"]
        conditions = region[1:] if isinstance(region, list) and region[0] == "and" else [region] if region not in (None, ["const", "true"]) else []
        if any(c[0] == "eq" and c[2] == 0 and isinstance(c[1], str) and c[1] in nonzero for c in conditions):
            continue
        for found in case["solutions"]:
            value = ["eq", x, found[x]]
            parts.append(["and", *conditions, value] if conditions else value)
    defined = [["ne", d, 0] for d in denominators(equation)]  # the text that Lean checks says so for each denominator
    left = ["and", *defined, equation] if defined else equation
    return ["iff", left, ["const", "false"] if not parts else parts[0] if len(parts) == 1 else ["or", *parts]]


def denominators(e):
    if not isinstance(e, list):
        return []
    return [*([e[2]] if e[0] == "divide" and not isinstance(e[2], int) else []), *(d for x in e[1:] for d in denominators(x))]


def not_offered(what):
    def call(system, step, results):
        raise NotOffered(what, "no such name in the package at this commit")
    return call


OPERATIONS = {"evaluate": evaluate, "interrupt": interrupt, "compile_function": not_offered("functions for arrays of numbers"), "generate_code": not_offered("source code in other languages"),
              "plot": not_offered("plots"), "prove": prove, "list_permutations": not_offered("lists of permutations")}

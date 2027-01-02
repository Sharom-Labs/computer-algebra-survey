"""The claim of a proof, in the survey's own words, as a statement for Lean 4 with Mathlib, Rocq with its standard real numbers, or Isabelle/HOL.

The survey writes this statement, not the system under test. The system's proof has to be accepted for exactly this text, so that a proof of something
weaker doesn't count. The steps: the checker compares the claim with the question; the prover accepts `survey_check` below and lists its axioms,
where anything beyond the usual ones, such as `sorryAx`, is refused; and the compiled files are checked once more by a separate small checker
(leanchecker, coqchk; Isabelle has none). None of it was run through a prover yet. `python3 checker/statements.py` prints all statements.
"""
from expressions import show

SPACE = {"real": ("ℝ", "R", "real"), "integer": ("ℤ", "Z", "int"), "natural": ("ℕ", "nat", "nat"), "complex": ("ℂ", "C", "complex"), "rational": ("ℚ", "Q", "rat")}
LEAN, ROCQ, ISABELLE = range(3)
NAMES = ("Lean 4", "Rocq", "Isabelle/HOL")
FUNCTIONS = {"sqrt": ("Real.sqrt", "sqrt", "sqrt"), "exp": ("Real.exp", "exp", "exp"), "log": ("Real.log", "ln", "ln"), "sin": ("Real.sin", "sin", "sin"), "cos": ("Real.cos", "cos", "cos"), "tan": ("Real.tan", "tan", "tan"),
             "cot": ("Real.cot", None, "cot"), "sec": ("Real.sec", None, "sec"), "csc": ("Real.csc", None, "cosec"), "arctan": ("Real.arctan", "atan", "arctan"), "arcsin": ("Real.arcsin", "asin", "arcsin"), "abs": ("abs", "Rabs", "abs")}
SIGNS = {"positive": "0 < {}", "negative": "{} < 0", "nonnegative": "0 ≤ {}", "nonzero": "{} ≠ 0"}


class NoWords(ValueError):
    """Nothing in this prover's standard library, or not written here yet."""


def put_in(e, name, new):
    return new if e == name else [put_in(x, name, new) for x in e] if isinstance(e, list) and e[:1] not in (["const"], ["decimal"]) else e


def complex_valued(e, kinds):
    """Does it hold a complex letter outside of an absolute value?"""
    if isinstance(e, str):
        return kinds.get(e) == "complex"
    return isinstance(e, list) and e[0] not in ("abs", "const", "decimal") and any(complex_valued(x, kinds) for x in e[1:])


def term(e, p, kinds):
    """One expression with every argument in brackets. kinds["field"] is "complex" inside a relation or an absolute value of complex numbers."""
    t = lambda x: term(x, p, kinds)
    field = kinds.get("field")
    if isinstance(e, list) and e[0] in ("eq", "ne") and not field and any(complex_valued(x, kinds) for x in e[1:]):
        return term(e, p, {**kinds, "field": "complex"})
    if isinstance(e, list) and e[0] == "abs" and complex_valued(e[1], kinds):
        return ("‖{}‖", "(Cmod {})", "(cmod {})")[p].format(term(e[1], p, {**kinds, "field": "complex"}))
    if field == "complex":
        if isinstance(e, int):
            return (f"({e} : ℂ)", f"(RtoC {e})", f"({e}::complex)")[p]
        if isinstance(e, list) and e[0] == "sqrt":
            if p == ROCQ:
                raise NoWords("the square root of a complex number in Rocq")
            return f"({t(e[1])} ^ (1 / 2 : ℂ))" if p == LEAN else f"(csqrt {t(e[1])})"
        if isinstance(e, list) and (e[0] in FUNCTIONS or e[0] == "power" and not isinstance(e[2], int)):
            raise NoWords(f"{e[0]} of complex numbers")
        if p == ROCQ and isinstance(e, list) and e[0] == "power":
            return f"(Cpow {t(e[1])} {e[2]})"
    if isinstance(e, int):
        return f"({e} : ℝ)" if p == LEAN and not kinds.get("whole") else f"({e})" if p != ISABELLE or kinds.get("whole") else f"({e}::real)"
    if isinstance(e, str):
        whole = kinds.get(e) in ("integer", "natural")
        if whole and not kinds.get("whole"):
            return {LEAN: f"({e} : ℝ)", ROCQ: f"({'IZR' if kinds[e] == 'integer' else 'INR'} {e})", ISABELLE: f"(real_of_int {e})" if kinds[e] == "integer" else f"(real {e})"}[p]
        return e
    h, *a = e
    if h == "const":
        out = {"pi": ("Real.pi", "PI", "pi"), "true": ("True", "True", "True"), "false": ("False", "False", "False"), "e": ("(Real.exp 1)", "(exp 1)", "(exp 1)")}.get(a[0])
        if out is None:
            raise NoWords(a[0])
        return out[p]
    if h == "decimal":
        from fractions import Fraction
        f = Fraction(a[0])
        return t(["divide", f.numerator, f.denominator])
    if h in ("add", "subtract", "multiply", "divide"):
        return "(" + {"add": " + ", "subtract": " - ", "multiply": " * ", "divide": " / "}[h].join(map(t, a)) + ")"
    if h == "negate":
        return f"(- {t(a[0])})"
    if h == "power":
        if isinstance(a[1], int) and a[1] >= 0:
            return f"({t(a[0])} ^ {a[1]})"
        if p == ISABELLE:
            return f"({t(a[0])} powr {t(a[1])})"
        if isinstance(a[1], str) and kinds.get(a[1]) in ("natural", "integer") or isinstance(a[1], list):
            inner = term(a[1], p, {**kinds, "whole": True})
            natural = all(kinds.get(x) == "natural" for x in a[1][1:] if isinstance(x, str)) if isinstance(a[1], list) else kinds[a[1]] == "natural"
            return f"({t(a[0])} ^ {inner})" if p == LEAN else f"({t(a[0])} ^ {inner}%nat)" if natural else f"(powerRZ {t(a[0])} {inner}%Z)"
        return f"({t(a[0])} ^ {t(a[1])})" if p == LEAN else f"(Rpower {t(a[0])} {t(a[1])})"
    if h in ("eq", "ne", "lt", "le", "gt", "ge"):
        sign = {"eq": ("=", "=", "="), "ne": ("≠", "<>", "≠"), "lt": ("<", "<", "<"), "le": ("≤", "<=", "≤"), "gt": (">", ">", ">"), "ge": ("≥", ">=", "≥")}[h][p]
        return f"({t(a[0])} {sign} {t(a[1])})"
    if h in ("and", "or"):
        return "(" + {"and": (" ∧ ", " /\\ ", " ∧ "), "or": (" ∨ ", " \\/ ", " ∨ ")}[h][p].join(map(t, a)) + ")"
    if h == "not":
        return f"({('¬', '~', '¬')[p]} {t(a[0])})"
    if h == "implies":
        return f"({t(a[0])} {('→', '->', '⟶')[p]} {t(a[1])})"
    if h == "iff":
        return f"({t(a[0])} {('↔', '<->', '⟷')[p]} {t(a[1])})"
    if h == "sum":
        body, k, low, high = a
        inner = {**kinds, k: "integer" if kinds.get("whole_sum") else kinds.get(k, "natural")}
        whole = lambda x: term(x, p, {**inner, "whole": True})
        if p == ROCQ:
            if low not in (0, 1):
                raise NoWords("a sum that starts elsewhere")
            g = term(body, p, {**inner, k: "natural"})
            return f"(sum_f_R0 (fun {k} : nat => {g if low == 0 else f'(if Nat.eqb {k} 0 then 0 else {g})'}) ({whole(high)})%nat)"  # an empty sum, n = 0, has to be 0
        return f"(∑ {k} ∈ Finset.Icc {whole(low)} {whole(high)}, {term(body, p, inner)})" if p == LEAN else f"(∑{k}={whole(low)}..{whole(high)}. {term(body, p, inner)})"
    if h == "binomial":
        x, y = (term(v, p, {**kinds, "whole": True}) for v in a)
        if any(kinds.get(v) != "natural" for v in a if isinstance(v, str)):
            raise NoWords("binomials of anything but natural numbers")
        return (f"(Nat.choose {x} {y} : ℝ)", f"(Binomial.C {x}%nat {y}%nat)", f"(real ({x} choose {y}))")[p]
    if h == "has_integral":  # the function has to be integrable too: an integral that doesn't exist is 0 in Lean
        f, x, low, high, v = a
        inner = {**kinds, x: "real"}
        g = term(f, p, inner)
        return {LEAN: f"(IntervalIntegrable (fun {x} : ℝ => {g}) MeasureTheory.volume {t(low)} {t(high)} ∧ (∫ {x} in ({t(low)})..({t(high)}), {g}) = {t(v)})",
                ROCQ: f"(is_RInt (fun {x} : R => {g}) {t(low)} {t(high)} {t(v)})",  # Coquelicot
                ISABELLE: f"(((λ{x}::real. {g}) has_integral {t(v)}) {{{t(low)}..{t(high)}}})"}[p]
    if h == "has_limit":
        f, x, to, v = a
        g = term(f, p, {**kinds, x: "real"})
        return {LEAN: f"(Filter.Tendsto (fun {x} : ℝ => {g}) (nhdsWithin {t(to)} {{{t(to)}}}ᶜ) (nhds {t(v)}))", ROCQ: f"(is_lim (fun {x} : R => {g}) {t(to)} {t(v)})", ISABELLE: f"(((λ{x}::real. {g}) ⤏ {t(v)}) (at {t(to)}))"}[p]
    if h == "has_derivative":
        f, x, d = a
        g = term(f, p, {**kinds, x: "real"})
        return {LEAN: f"(HasDerivAt (fun {x} : ℝ => {g}) {t(d)} {x})", ROCQ: f"(is_derive (fun {x} : R => {g}) {x} {t(d)})", ISABELLE: f"(((λ{x}::real. {g}) has_real_derivative {t(d)}) (at {x}))"}[p]
    if h in FUNCTIONS and FUNCTIONS[h][p]:
        return f"({FUNCTIONS[h][p]} {t(a[0])})"
    raise NoWords(f"{h} in {NAMES[p]}: {show(e)[:80]}")


def statement(claim, prover):
    """The whole statement, with its letters and conditions in front."""
    p = NAMES.index(prover)
    kinds = {n: d["domain"] for n, d in claim["for"].items()}
    given = [SIGNS[d["sign"]].format(f"({n} : {SPACE[d['domain']][0]})" if p == LEAN else n) for n, d in claim["for"].items() if d.get("sign")]
    if p == ROCQ:
        given = [f"({g.replace('≤', '<=').replace('≠', '<>')})" + {"natural": "%nat", "integer": "%Z"}.get(kinds[n], "") for g, n in zip(given, [n for n, d in claim["for"].items() if d.get("sign")])]
    given += [term(g, p, kinds) for g in claim.get("given", [])]
    says = term(claim["says"], p, kinds)
    arrow = (" → ", " -> ", " ⟶ ")[p]
    body = arrow.join([*given, says])
    words = " ".join(f"({n} : {SPACE[d['domain']][p]})" if p != ISABELLE else f"({n}::{SPACE[d['domain']][p]})" for n, d in claim["for"].items())
    return (f"∀ {words}, {body}" if p == LEAN else f"forall {words}, {body}" if p == ROCQ else f"∀{words}. {body}") if words else body


WRAP = {
    "Lean 4": "import Mathlib\nimport Answer\n\ntheorem survey_check : {} :=\n  Answer.survey_answer\n\n#print axioms survey_check\n",
    "Rocq": "From Coq Require Import Reals ZArith Lia.\nFrom Coquelicot Require Import Coquelicot.\nRequire Import Answer.\nOpen Scope R_scope.\n\nTheorem survey_check : {}.\nProof. exact Answer.survey_answer. Qed.\n\nPrint Assumptions survey_check.\n",
    "Isabelle/HOL": "theory Check imports Complex_Main \"HOL-Analysis.Analysis\" Answer begin\n\ntheorem survey_check: \"{}\"\n  by (rule Answer.survey_answer)\n\nthm_oracles survey_check\n\nend\n",
}


def check_file(claim, prover):
    """The file that the prover has to accept; Answer is the file that the system under test wrote."""
    return WRAP[prover].format(statement(claim, prover))


if __name__ == "__main__":
    import json
    from pathlib import Path
    root = Path(__file__).parent.parent
    for f in sorted((root / "problems/formal-proofs").glob("*.json")):
        claim = json.loads((root / "tests/areas/practical" / f.name).read_text())["right"][0]["claim"]
        print("\n" + json.loads(f.read_text())["name"])
        for prover in NAMES:
            try:
                print(f"  {prover}: {statement(claim, prover)}")
            except NoWords as error:
                print(f"  {prover}: not written yet: {error}")

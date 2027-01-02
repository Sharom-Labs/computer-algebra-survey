"""Algebra, logic, whole numbers, recurrences, and optimization."""
HEADS = {"gcd": "GCD", "lcm": "LCM", "mod": "Mod", "power_mod": "PowerMod", "inverse_mod": "ModularInverse", "totient": "EulerPhi", "divisor_sum": "DivisorSigma", "is_prime": "PrimeQ", "next_prime": "NextPrime",
         "prime_count": "PrimePi", "multiplicative_order": "MultiplicativeOrder", "jacobi_symbol": "JacobiSymbol", "fibonacci": "Fibonacci", "catalan_number": "CatalanNumber", "stirling2": "StirlingS2", "stirling1": "StirlingS1",
         "partition_count": "PartitionsP", "bell_number": "BellB", "xor": "Xor", "implies": "Implies", "iff": "Equivalent"}
READ = {"LucasL": lambda r, a: ["add", ["fibonacci", ["subtract", r(a[0]), 1]], ["fibonacci", ["add", r(a[0]), 1]]] if len(a) == 1 else ["opaque", "LucasL"],
        "Pochhammer": lambda r, a: ["divide", ["gamma", ["add", r(a[0]), r(a[1])]], ["gamma", r(a[0])]],
        "KroneckerDelta": lambda r, a: ["piecewise", ["list", 1, ["eq", r(a[0]), r(a[1]) if len(a) > 1 else 0]], ["list", 0, ["const", "true"]]] if len(a) < 3 else ["opaque", "KroneckerDelta"]}
HELP = r"""
SetAttributes[survey$optimum, HoldFirst];
survey$optimum[call_, names_] := Module[{found, approached = False},  (* the message says that no place reaches the value *)
  Check[found = call, approached = True, {Maximize::wksol, Minimize::wksol}];
  Replace[found, {v_, rules_List} :> {v, If[FreeQ[rules, Indeterminate | DirectedInfinity] && ! approached, names /. rules, False]}]];
survey$modulo[equations_, names_, n_] := Replace[Solve[equations, names, Modulus -> n], _Solve :> {ToRules[Reduce[equations, names, Modulus -> n]]}];
survey$assignments[formula_, names_] := Thread[names -> #] & /@ SatisfiabilityInstances[formula, names, All];
survey$vectors[{values_, vectors_}] := ({#[[1, 1]], DeleteCases[#[[All, 2]], {0 ..}]} &) /@ GatherBy[Transpose[{values, vectors}], First];
"""


def all_of(parts):
    return " && ".join(parts) or "True"


def facts(job, unknowns):
    """What the problem says about the unknowns, as conditions. The rest stays in $Assumptions."""
    names = [job.names.there[u] for u in unknowns]
    return [job.facts[u] for u in unknowns if u in job.facts] + [a for a in job.assume if any(n in a for n in names)]


def boolean(job):
    return any(d["domain"] == "boolean" for d in job.symbols.values())


def solve(job, s):
    equations, unknowns = [job.w(e) for e in s["equations"][1:]], s["unknowns"][1:]
    if all(job.symbols[u]["domain"] == "boolean" for u in unknowns):
        return f"survey$assignments[{all_of(equations)}, {job.w(s['unknowns'])}]"
    if len(facts(job, unknowns)) > sum(u in job.facts for u in unknowns) and all(d["domain"] in ("integer", "natural") for d in job.symbols.values()):
        return f"survey$solve[{all_of(equations + facts(job, unknowns))}, {job.w(s['unknowns'])}, Integers]"
    return None


def decide(job, s):
    return f"TautologyQ[{job.w(s['claim'])}]" if boolean(job) and not s.get("structural") else None


def factor(job, s):
    option = f"Extension -> {job.w(s['extension'])}" if "extension" in s else f"Modulus -> {s['modulus']}" if "modulus" in s else None
    return option and f"Factor[{job.w(s['of'])}, {option}]"


def count(job, s):
    unknowns = s["unknowns"][1:]
    return f"Length[Solve[{all_of([job.w(e) for e in s['equations'][1:]] + facts(job, unknowns))}, {job.w(s['unknowns'])}]]"


def groebner(job, s):
    order = {"lexicographic": "Lexicographic", "graded reverse lexicographic": "DegreeReverseLexicographic"}[s["order"]]
    return f"GroebnerBasis[{job.w(s['equations'])}, {job.w(s['unknowns'])}, MonomialOrder -> {order}]"


def quantified(name):
    return lambda job, s: f"Reduce[{name}[{job.w(s['variables'])}, {job.w(s['claim'])}], Reals]"


def recurrence(job, s):
    n, there = job.names.there[s["variable"]], job.names.there
    equations = [job.w(e) for e in s["equations"][1:]] + [f"{there[f]}[{job.w(at)}] == {job.w(v)}" for f, _, at, v in s.get("initial", [])]
    return f"RSolve[{{{', '.join(equations)}}}, {{{', '.join(f'{there[f]}[{n}]' for f in s['functions'])}}}, {n}]"


def optimum(name):
    def call(job, s):
        conditions = [job.w(c) for c in s["constraints"][1:]] + facts(job, s["variables"][1:])
        conditions = [c for c in conditions if not (c.startswith("Element[") and c.endswith(", Reals]"))]  # that is the default
        return f"survey$optimum[{name}[{{{job.w(s['of'])}, {all_of(conditions)}}}, {job.w(s['variables'])}], {job.w(s['variables'])}]"
    return call


def filled(form):
    """A call with the fields of the step put in."""
    return lambda job, s: form.format(**{k: job.w(v) for k, v in s.items() if k not in ("name", "operation", "modulus", "order")}, **{k: s[k] for k in ("modulus",) if k in s})


CALLS = {
    "solve": solve, "decide": decide, "factor": factor, "count_solutions": count, "groebner_basis": groebner, "exists": quantified("Exists"), "for_all": quantified("ForAll"),
    "solve_recurrence": recurrence, "minimize": optimum("Minimize"), "maximize": optimum("Maximize"),
    "solve_mod": filled("survey$modulo[{equations}, {unknowns}, {modulus}]"),
    "partial_fractions": lambda job, s: f"Apart[{job.w(s['of'])}, {job.w(s['variable'])}]" if "extension" not in s else f"Apart[Factor[{job.w(s['of'])}, Extension -> {job.w(s['extension'])}], {job.w(s['variable'])}]",
    **{k: filled(v) for k, v in {
        "factor_integer": "FactorInteger[{of}]", "eliminate": "Eliminate[{equations}, {variables}]", "coefficient": "SeriesCoefficient[{of}, {{{variable}, 0, {power}}}]",
        "group_order": "GroupOrder[PermutationGroup[PermutationCycles /@ {generators}]]", "eigenvectors": "survey$vectors[Eigensystem[{of}]]", "nullspace": "NullSpace[{of}]", "rank": "MatrixRank[{of}]",
        "pseudoinverse": "PseudoInverse[{of}]", "least_squares": "LeastSquares[{of}, {right}]", "jordan_form": "JordanDecomposition[{of}]", "qr_decomposition": "MapAt[ConjugateTranspose, QRDecomposition[{of}], 1]",
        "cholesky": "ConjugateTranspose[CholeskyDecomposition[{of}]]", "matrix_exponential": "MatrixExp[{of}]", "matrix_power": "MatrixPower[{of}, {exponent}]", "matrix_square_root": "MatrixPower[{of}, 1/2]",
        "characteristic_polynomial": "CharacteristicPolynomial[{of}, {variable}]", "minimal_polynomial": "MinimalPolynomial[{of}, {variable}]", "polynomial_gcd": "Apply[PolynomialGCD, {of}]",
        "polynomial_division": "PolynomialQuotientRemainder[{of}, {by}, {variable}]", "discriminant": "Discriminant[{of}, {variable}]", "simplify_logic": "BooleanMinimize[{of}]", "conjunctive_form": "BooleanConvert[{of}, \"CNF\"]",
    }.items()},
}


# ---------------------------------------------------------------- answers

def head(tree):
    return tree[0] if isinstance(tree, list) else tree


def unsolved(job, out):
    return {"kind": "none", "why": f"unsolved: {job.names.restore(out['text'])[:200]}"}


def rows(job, s, out):
    """Solutions, one list of rules each."""
    if head(out["tree"]) != "List":
        return unsolved(job, out)
    case = {"solutions": [], "families": [], "complete": True}
    for row in out["tree"][1:]:
        job.row(row, s["unknowns"][1:], case)
    return {"kind": "solutions", "cases": [case]}


def formulas(job, s, out):
    tree = out["tree"]
    if head(tree) != "List":
        return unsolved(job, out)
    read = [{job.names.back.get(rule[1][0]): job.reader.read(rule[2]) for rule in row[1:]} for row in tree[1:]]
    if any(set(x) != set(s["functions"]) for x in read):
        return unsolved(job, out)
    return {"kind": "solutions", "cases": [{"solutions": read, "complete": True}]}


def value_or(*undone):
    """Unsolved if the call comes back as it was."""
    def answer(job, s, out):
        if head(out["tree"]) in undone:
            return unsolved(job, out)
        return {"kind": "truth", "value": out["tree"] == "True"} if out["tree"] in ("True", "False") else None
    return answer


def assignments(job, s, out):
    return rows(job, s, out) if all(job.symbols[u]["domain"] == "boolean" for u in s["unknowns"][1:]) else None


ANSWERS = {"solve": assignments, "solve_mod": rows, "solve_recurrence": formulas, "minimize": value_or("Minimize"), "maximize": value_or("Maximize"), "exists": value_or("Reduce", "Exists"), "for_all": value_or("Reduce", "ForAll"),
           "count_solutions": value_or("Length")}

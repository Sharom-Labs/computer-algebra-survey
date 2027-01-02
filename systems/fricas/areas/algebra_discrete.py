"""Equations, algebra, and integers. radicalSolve for equations of rational functions, and solve for all others."""
from adapter_parts import MANUAL, free, unsolved, value
from area_files import NotOffered
from convert import ATOM
from expressions import walk
from possible import possible, unnamed

HEADS = {"gcd": "gcd", "lcm": "lcm", "mod": "positiveRemainder", "power_mod": "powmod", "inverse_mod": "invmod", "totient": "eulerPhi", "is_prime": "prime?", "next_prime": "nextPrime", "jacobi_symbol": "jacobi", "fibonacci": "fibonacci",
         "stirling2": "stirling2", "stirling1": "stirling1", "partition_count": "partition", "bernoulli": "bernoulli"}


def order_modulo(w, a):
    if not isinstance(a[1], int) or any(a[1] % k == 0 for k in range(2, int(a[1]**0.5) + 1)):
        raise NotOffered("the order of a number modulo one that isn't prime", f"{MANUAL}PrimeField.html")
    return f"order({w(a[0], ATOM)}::PF({a[1]}))"


WRITE = {"multiplicative_order": order_modulo, "divisor_sum": lambda w, a: f"sumOfKthPowerDivisors({w(a[1])}, {w(a[0])})"}
READ = {"sumOfKthPowerDivisors": lambda r, a: ["divisor_sum", r(a[1]), r(a[0])]}
RATIONAL = {"add", "subtract", "multiply", "divide", "negate", "eq", "list", "matrix"}


def rational(e, symbols=None):
    """A rational function of all its symbols?"""
    if isinstance(e, (int, str)):
        return True
    if e[0] == "decimal" or e == ["const", "i"]:
        return True
    if e[0] == "power":
        return isinstance(e[2], int) and rational(e[1])
    return e[0] in RATIONAL and all(map(rational, e[1:]))


def degree(e, unknowns):
    """In the unknowns together, for a polynomial in them; 2 for anything else"""
    if not isinstance(e, list) or not free(e, unknowns):
        return int(e in unknowns if isinstance(e, str) else 0)
    head, *a = e
    each = [degree(x, unknowns) for x in a]
    return max(each) if head in ("add", "subtract", "negate", "eq") else sum(each) if head == "multiply" else each[0] if head == "divide" and not free(a[1], unknowns) else 2


def solve(job, s):
    """solve for linear equations, because radicalSolve wants a finite number of solutions"""
    equations, unknowns = s["equations"][1:], s["unknowns"][1:]
    kinds = {job.symbols[u]["domain"] for u in unknowns}
    if any(e[0] != "eq" for e in equations):
        raise NotOffered("solving inequalities" if kinds - {"boolean"} else "solving formulas of logic", MANUAL)
    if "boolean" in kinds:
        raise NotOffered("solving formulas of logic", MANUAL)
    if kinds & {"integer", "natural"}:
        raise NotOffered("solving equations in integers", MANUAL)
    one = len(equations) == len(unknowns) == 1
    if any(x[0] == "matrix" for e in equations for x in e[1:] if isinstance(x, list)):
        raise NotOffered("equations between matrices", MANUAL)
    given = f"{job.w(equations[0]) if one else job.w(s['equations'])}, {job.w(unknowns[0]) if one else job.w(s['unknowns'])}"
    if all(map(rational, equations)):
        return f"{'solve' if job.style == 'other' or max(degree(e, unknowns) for e in equations) < 2 else 'radicalSolve'}({given})"
    typed = "::EQ(EXPR(INT))" if one else "::List(EQ(EXPR(INT)))"
    return f"solve(({job.w(equations[0])}){typed}, {job.w(unknowns[0])})" if one else f"solve({job.w(s['equations'])}{typed}, {job.w(s['unknowns'])})"


def solved(job, s, out):
    """[x = 1, x = 2] for one unknown, and [[x = 1, y = 2], ...] for several"""
    got, unknowns = value(job, out), s["unknowns"][1:]
    if not isinstance(got, list) or got[0] != "list":
        return None
    rows = [x[1:] if x[0] == "list" else [x] for x in got[1:]]
    solutions = []
    for row in rows:
        values = {u: u for u in unknowns}
        for e in row:
            if e[0] != "eq" or not isinstance(e[1], str) and e[1:] != [0, 0]:
                return unsolved(out["text"])
            if e[1] in values:
                values[e[1]] = e[2]
        if any(v != u and any(x in list(walk(v)) for x in unknowns if values[x] != x) for u, v in values.items()):
            return unsolved(out["text"])
        solutions.append(values)
    new = sorted(job.reader.new)
    solutions = [unnamed(values, new) for values in solutions]
    families = [x for x in solutions if any(free(v, new) for v in x.values())]
    solutions = [x for x in solutions if x not in families]
    if not solutions and not families and all(map(rational, s["equations"][1:])) and job.style != "other":  # radicalSolve leaves out what has no radicals
        return unsolved("radicalSolve gives the empty list")
    solutions, note = possible(solutions, job.symbols if s["operation"] == "solve" else {}, "FriCAS")
    return {"kind": "solutions", "cases": [{"solutions": solutions, **({"families": [{"element": x, "parameters": {c: "any" for c in sorted({c for v in x.values() for c in free(v, new)})}} for x in families]} if families else {}), "complete": True}], **note}


def numerically(job, s):
    equations, unknowns = s["equations"][1:], s["unknowns"][1:]
    if len(unknowns) > 1 or not all(map(rational, equations)):
        raise NotOffered("numerical solutions of equations that aren't rational", f"{MANUAL}FloatingRealPackage.html")
    return f"solve({job.w(equations[0])}, 1/10^20)"


def numbers(job, s, out):
    answer = solved(job, {**s, "equations": ["list"]}, out)
    for case in (answer or {}).get("cases", []):
        case["complete"] = False
    return answer


def factor(job, s):
    if "modulus" in s:
        names = [n for n in job.symbols if free(s["of"], [n])]
        if len(names) != 1:
            raise NotImplementedError("factoring polynomials with several variables modulo a number")
        return f"factor({job.p(s['of'])}::UP({job.names.there[names[0]]}, PF({s['modulus']})))"
    if "extension" in s:
        roots = s["extension"][1:] if s["extension"][0] == "list" else [s["extension"]]
        if roots == [["const", "i"]]:
            return f"factor({job.p(s['of'])}::POLY(COMPLEX INT))"
        return f"factor({job.w(s['of'])}, [{', '.join(map(job.w, roots))}])"


def partial_fractions(job, s):
    if "extension" in s:
        raise NotOffered("partial fractions with roots as coefficients", f"{MANUAL}PartialFraction.html")
    x = job.name(s)
    return f"(zz1 := {job.p(s['of'])}::FRAC(UP({x}, FRAC(INT))); padicFraction(partialFraction(numer(zz1), factor(denom(zz1)))))", {"whole": "wholePart(R)", "terms": f"[t.num::FRAC(UP({x}, FRAC(INT)))/t.d_fact^t.d_exp for t in fractionalTerms(R)]"}


def fractions(job, s, out):
    whole, terms = value(job, out, "whole"), value(job, out, "terms")
    return None if whole is None or terms is None else {"kind": "value", "value": ["add", whole, *terms[1:]]}


def integer(job, s):
    return f"factor({job.w(s['of'])})", {"all": "R", "primes": "[t.factor for t in factors(R)]", "exponents": "[t.exponent for t in factors(R)]"}


def integer_factors(job, s, out):
    p, n = value(job, out, "primes"), value(job, out, "exponents")
    return p and n and {"kind": "value", "value": ["list", *(["list", a, b] for a, b in zip(p[1:], n[1:]))]}


def eigenvectors(job, s):
    return f"radicalEigenvectors({job.w(s['of'])})", {"values": "[v.radval for v in R]", "vectors": "[v.radvect for v in R]"}


def pairs(job, s, out):
    values, vectors = value(job, out, "values"), value(job, out, "vectors")
    if values is None or vectors is None:
        return None
    column = lambda m: ["list", *(row[1] for row in m[1:])]
    return {"kind": "value", "value": ["list", *(["list", v, ["list", *map(column, rows[1:])]] for v, rows in zip(values[1:], vectors[1:]))]}


def groebner(job, s):
    order = {"lexicographic": "DMP", "graded reverse lexicographic": "HDMP"}[s["order"]]
    return f"groebner([{', '.join(job.w(['subtract', *e[1:]] if e[0] == 'eq' else e) for e in s['equations'][1:])}]::List({order}({job.w(s['unknowns'])}, FRAC(INT))))"


def eliminate(job, s):
    """The Groebner basis for the lexicographic order, in which the variables that have to go come first"""
    gone = s["variables"][1:]
    names = [*gone, *(x for x in job.symbols if x not in gone and free(s["equations"], [x]))]
    return f"groebner([{', '.join(job.w(['subtract', *e[1:]]) for e in s['equations'][1:])}]::List(DMP([{', '.join(job.names.there[n] for n in names)}], FRAC(INT))))"


def eliminated(job, s, out):
    got = value(job, out)
    found = [["eq", e, 0] for e in (got or ["list"])[1:] if not free(e, s["variables"][1:])]
    return {"kind": "value", "value": found[0] if len(found) == 1 else ["and", *found]} if found else None


def continued_fraction(job, s):
    if free(s["of"], job.symbols):
        x = job.name(s)
        return f"continuedFraction({job.p(s['of'])}::FRAC(UP({x}, FRAC(INT))))", {"all": "[t for t in entries(complete(partialQuotients(R)))]"}
    raise NotImplementedError("the continued fraction of a number")


def division(job, s):
    if "variable" not in s:
        raise NotImplementedError("division of polynomials with several variables")
    kind = f"UP({job.name(s)}, FRAC(INT))"
    return f"divide({job.p(s['of'])}::{kind}, {job.p(s['by'])}::{kind})", {"quotient": "R.quotient", "remainder": "R.remainder"}


def divided(job, s, out):
    q, r = value(job, out, "quotient"), value(job, out, "remainder")
    return None if q is None or r is None else {"kind": "value", "value": ["list", q, r]}


def coefficient(job, s):
    if not isinstance(s["power"], int):
        raise NotOffered("coefficients whose power is a symbol", f"{MANUAL}UnivariateTaylorSeries.html")
    return f"coefficient(taylor({job.e(s['of'])}, {job.name(s)} = 0), {s['power']})"


def power(job, s):
    if not isinstance(s["exponent"], int):
        raise NotOffered("powers of a matrix with a symbol as exponent", f"{MANUAL}Matrix.html")
    return f"{job.p(s['of'])}^{job.p(s['exponent'])}"


def pseudoinverse(job, s):
    return f"generalizedInverse({job.w(s['of'])}::MATRIX(FRAC(INT)))$InnerMatrixLinearAlgebraFunctions(FRAC(INT), VECTOR(FRAC(INT)), VECTOR(FRAC(INT)), MATRIX(FRAC(INT)))"


def group_order(job, s):
    each = [f"coercePreimagesImages([[i for i in 1..{len(g) - 1}], {job.w(g)}])$Permutation(Integer)" for g in s["generators"][1:]]
    return f"order(permutationGroup([{', '.join(each)}]))"


def plain(form):
    return lambda job, s: form.format(**{k: job.w(v) for k, v in s.items() if k not in ("name", "operation")})


def absent(what, where=MANUAL):
    """An operation that the list of FriCAS's functions doesn't have."""
    def refuse(job, s):
        raise NotOffered(what, where)
    return refuse


OPTIMUM, LOGIC, MATRIX = absent("exact minima and maxima"), absent("formulas of logic"), f"{MANUAL}Matrix.html"
QUANTIFIERS = absent("quantifiers over the reals", f"{MANUAL}CylindricalAlgebraicDecompositionPackage.html: only the cells of the decomposition")


CALLS = {
    "exists": QUANTIFIERS, "for_all": QUANTIFIERS, "solve": solve, "solve_numerically": numerically, "factor": factor, **{op: OPTIMUM for op in ("minimize", "maximize", "minimum", "maximum", "infimum", "argmax")}, "simplify_logic": LOGIC, "conjunctive_form": LOGIC,
    "solve_recurrence": absent("solving recurrences"), "partial_fractions": partial_fractions, "factor_integer": integer, "eigenvectors": eigenvectors, "groebner_basis": groebner, "eliminate": eliminate, "continued_fraction": continued_fraction,
    "polynomial_division": division, "coefficient": coefficient, "matrix_power": power, "pseudoinverse": pseudoinverse, "group_order": group_order,
    "solve_mod": absent("solving equations modulo a number"), "count_solutions": absent("solving equations in integers"),
    "minimal_polynomial": absent("the minimal polynomial of a number"), "least_squares": absent("least squares for a matrix", MATRIX), "qr_decomposition": absent("the QR decomposition", MATRIX),
    "cholesky": absent("the Cholesky decomposition", MATRIX), "jordan_form": absent("the Jordan form", MATRIX), "matrix_exponential": absent("the exponential of a matrix", MATRIX), "matrix_square_root": absent("the square root of a matrix", MATRIX),
    "nullspace": plain("nullSpace({of})"), "rank": plain("rank({of})"), "characteristic_polynomial": plain("characteristicPolynomial({of}, {variable})"), "discriminant": plain("discriminant({of}, {variable})"), "polynomial_gcd": plain("gcd({of})"),
}
ANSWERS = {"solve": solved, "solve_numerically": numbers, "partial_fractions": fractions, "factor_integer": integer_factors, "eigenvectors": pairs, "eliminate": eliminated, "polynomial_division": divided}

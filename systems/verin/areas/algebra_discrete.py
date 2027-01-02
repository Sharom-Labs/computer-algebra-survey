"""Algebra and whole numbers with Verin.

It has no formulas of logic, recurrences, or optimization yet: `NAMES` were looked for in the package at this commit."""
import verin as V
from area_files import NotOffered
from verin import number_theory


NAMES = "no such name in the package at this commit"


def lacks(what, where=NAMES):
    """An entry for something that Verin doesn't have."""
    def refuse(*_):
        raise NotOffered(what, where)
    return refuse


def number(x):
    return int(str(x))


def whole(name, f):
    """For functions that take whole numbers, but no letters."""
    def g(*a):
        if not all(isinstance(x, V.Integer) for x in a):
            raise NotOffered(f"{name} of letters", "its help: the argument is a whole number")
        r = f(*map(number, a))
        return r if isinstance(r, bool) else V.Integer(r) if isinstance(r, int) else r
    return g


HEADS = {"totient": whole("euler_totient", number_theory.euler_totient), "is_prime": whole("is_prime", number_theory.is_prime), "next_prime": whole("next_prime", number_theory.next_prime),
         "gcd": lacks("the greatest common divisor of whole numbers", "the help of gcd: it is for polynomials"),
         **{f: lacks(f"the function {f}") for f in ("stirling1", "stirling2", "partition_count", "bell_number", "catalan_number", "fibonacci", "mod", "power_mod", "inverse_mod", "lcm", "multiplicative_order",
                                                    "jacobi_symbol", "prime_count", "xor", "implies", "iff", "real_cbrt")}}



def built(system, step, results, *fields):
    return [system.build(step[k], results) for k in fields]


def difference(e):
    """An equation of the survey as a polynomial that is 0."""
    return ["subtract", e[1], e[2]]


def tree(system, x):
    if isinstance(x, (list, tuple)):
        return ["list", *(tree(system, y) for y in x)]
    return x if isinstance(x, int) else system.read(system.finish(x))


def give(system, x):
    if isinstance(x, V.Expression) and str(x).startswith("exp(matrix("):
        return x, {"kind": "none", "why": f"unsolved: {x}"[:200]}
    return x, {"kind": "value", "value": tree(system, x)}


def holds(system, condition):
    """A case: is it ruled out (False), sure (True), or open (None) under the problem's assumptions?"""
    facts = V.Condition.true
    for fact in system.facts:
        facts = facts & fact
    if (facts.implies(condition) if system.facts else condition).always() is True:
        return True
    return False if (facts & condition).sometimes() is False else None


def by_cases(system, x, read):
    """The plain answer if there is one case, otherwise each case with its condition."""
    cases = [(c.condition, c) for c in x.cases] if len(getattr(x, "cases", None) or []) > 1 else [(None, x)]
    left = [(c, y, holds(system, c)) for c, y in cases] if len(cases) > 1 else [(None, x, True)]
    left = [r for r in left if r[2] is True] or [r for r in left if r[2] is None]
    if len(left) == 1:
        return x, {"kind": "value", "value": read(left[0][1])}
    return x, {"kind": "value", "value": ["piecewise", *(["list", read(y), system.read(c)] for c, y, _ in left)]}


def decide(system, step, results):
    """Predicates such as `is_prime` answer at once."""
    claim = None if step.get("structural") else system.build(step["claim"], results)
    return (claim, {"kind": "truth", "value": claim}) if isinstance(claim, bool) else None


def factor(system, step, results):
    if "modulus" in step or "extension" in step:
        raise NotOffered("factors over extensions and finite fields", "the help of Expression.factor: it has no option for the field, and it refuses elements of a PolynomialRing")


def factor_integer(system, step, results):
    found = number_theory.prime_factors(number(system.build(step["of"], results)))
    return found, {"kind": "value", "value": ["list", *(["list", p, k] for p, k in found.items())]}


def groebner(system, step, results):
    equations = [system.build(difference(e), results) for e in step["equations"][1:]]
    return give(system, V.groebner_basis(equations, system.build(step["unknowns"], results), order=step["order"].replace(" ", "_")))


def eliminate(system, step, results):
    """The members of a lexicographic Gröbner basis that are free of the variables."""
    away, letters = step["variables"][1:], [x for x in system.symbols if x in set(names(step["equations"]))]
    basis = V.groebner_basis([system.build(difference(e), results) for e in step["equations"][1:]], [system.symbols[x] for x in (*away, *(x for x in letters if x not in away))])
    left = [p for p in basis if not set(names(tree(system, p))) & set(away)]
    return give(system, left[0] if len(left) == 1 else left)


def names(e):
    return [e] if isinstance(e, str) else [x for y in e[1:] for x in names(y)] if isinstance(e, list) and e[0] != "const" else []


def coefficient(system, step, results):
    if not isinstance(step["power"], int):
        raise NotOffered("a coefficient with a letter for the power", "the help of Expression.series_expansion")
    f, x = built(system, step, results, "of", "variable")
    return give(system, f.series_expansion(x, at=0, up_to=step["power"]).coefficient_of(x ** step["power"]))


def eigenvectors(system, step, results):
    spaces, = [built(system, step, results, "of")[0].eigenvectors()]
    return by_cases(system, spaces, lambda all_spaces: ["list", *(["list", tree(system, s.eigenvalue), ["list", *(vector(system, v) for v in s.basis)]] for s in all_spaces)])


def vector(system, v):
    read = system.read(v)
    return ["list", *read[2:]] if read[0] == "opaque" else read


def nullspace(system, step, results):
    return by_cases(system, system.build(step["of"], results).null_space(), lambda s: ["list", *(vector(system, v) for v in s.basis)])


def decomposition(kind, *parts):
    def run(system, step, results):
        found = system.build(step["of"], results).decomposition(kind)
        return give(system, [getattr(found, p) for p in parts] if len(parts) > 1 else getattr(found, parts[0]))
    return run


def power(system, step, results):
    if not isinstance(step["exponent"], int):
        raise NotOffered("a power of a matrix with a letter for the exponent", "the help of Expression.matrix_power: the exponent is a whole number")
    return give(system, system.build(step["of"], results).matrix_power(step["exponent"]))


def partial_fractions(system, step, results):
    if "extension" in step:
        raise NotOffered("partial fractions over extensions", "the help of Expression.apart: it has no option for the field")
    f, x = built(system, step, results, "of", "variable")
    return give(system, f.apart(x))


def greatest_common_divisor(system, step, results):
    first, *rest = system.build(step["of"], results)
    for p in rest:
        first = V.gcd(first, p)
    return give(system, first)


def division(system, step, results):
    f, g, x = built(system, step, results, "of", "by", "variable")
    rest = f.reduce([g], [x])
    return give(system, [((f - rest) / g).cancel(), rest])


def solve_mod(system, step, results):
    unknowns = system.build(step["unknowns"], results)
    return system.solutions(system.conjunction(system.build(step["equations"], results)).solve(*unknowns, modulus=step["modulus"]), step["unknowns"][1:])


def solve(system, step, results):
    """`solve` takes equations joined by and, and single inequalities."""
    if "or" in heads(step["equations"]) or "not" in heads(step["equations"]):
        raise NotOffered("solving conditions joined by or and not", "the message of solve: it takes an equation, a conjunction of equations, or an expression")


def for_all(system, step, results):
    """`solve` has an option for an identity in one symbol; it takes inequalities too, but leaves them unsolved."""
    variables, letters = step["variables"][1:], [x for x in system.symbols if x in set(names(step["claim"])) - set(step["variables"][1:])]
    if len(variables) > 1:
        raise NotOffered("for all values of several letters", "the help of Expression.solve: for_all is one symbol")
    return system.solutions(system.build(step["claim"], results).solve(*(system.symbols[x] for x in letters), for_all=system.symbols[variables[0]]), letters)


def heads(e):
    return {e[0], *(h for x in e[1:] for h in heads(x))} if isinstance(e, list) else set()


OPERATIONS = {
    "solve_mod": solve_mod, "solve": solve, "for_all": for_all, "exists": lacks("there is a value"), "solve_recurrence": lacks("recurrences"), "minimize": lacks("optimization"), "maximize": lacks("optimization"),
    "simplify_logic": lacks("letters for true or false"), "conjunctive_form": lacks("letters for true or false"), "pseudoinverse": lacks("the pseudoinverse"), "least_squares": lacks("least squares"),
    "matrix_square_root": lacks("the square root of a matrix"), "group_order": lacks("groups of permutations"), "count_solutions": lacks("counting solutions"), "continued_fraction": lacks("continued fractions"),
    "decide": decide, "factor": factor, "factor_integer": factor_integer, "groebner_basis": groebner, "eliminate": eliminate, "coefficient": coefficient, "eigenvectors": eigenvectors, "nullspace": nullspace,
    "rank": lambda system, step, results: give(system, system.build(step["of"], results).rank()),
    "jordan_form": decomposition("jordan", "P", "J"), "qr_decomposition": decomposition("qr", "Q", "R"), "cholesky": decomposition("cholesky", "L"), "matrix_power": power,
    "matrix_exponential": lambda system, step, results: give(system, V.exp(system.build(step["of"], results))),
    "characteristic_polynomial": lambda system, step, results: give(system, system.build(step["of"], results).characteristic_polynomial(system.symbols[step["variable"]])),
    "minimal_polynomial": lambda system, step, results: give(system, system.build(step["of"], results).minimal_polynomial(system.symbols[step["variable"]])),
    "discriminant": lambda system, step, results: give(system, system.build(step["of"], results).discriminant(system.symbols[step["variable"]])),
    "partial_fractions": partial_fractions, "polynomial_gcd": greatest_common_divisor, "polynomial_division": division,
}

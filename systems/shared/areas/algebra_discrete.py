"""Algebra, logic, whole numbers, recurrences, and optimization with SymPy's interface."""
import sympy as S
from area_files import NotOffered
from sympy.calculus.util import maximum, minimum
from sympy.combinatorics import Permutation, PermutationGroup
from sympy.functions.combinatorial.numbers import stirling
from sympy.logic.boolalg import BooleanFunction
from sympy.ntheory.residue_ntheory import polynomial_congruence
from sympy.solvers.simplex import lpmax, lpmin


def numbers_only(name, f):
    """For functions that take whole numbers, but no letters."""
    def g(*a):
        if not all(S.sympify(x).is_Integer for x in a):
            raise NotOffered(f"{name} of letters", "https://docs.sympy.org/latest/modules/ntheory.html and https://docs.sympy.org/latest/modules/functions/combinatorial.html: it takes whole numbers")
        return S.sympify(f(*map(int, a)))
    return g


HEADS = {
    "gcd": numbers_only("gcd", S.igcd), "lcm": numbers_only("lcm", S.ilcm), "mod": S.Mod, "power_mod": numbers_only("powers modulo a number", pow), "inverse_mod": numbers_only("mod_inverse", S.mod_inverse),
    "totient": S.totient, "divisor_sum": lambda k, n: S.divisor_sigma(n, k), "is_prime": numbers_only("isprime", S.isprime), "next_prime": numbers_only("nextprime", S.nextprime), "prime_count": S.primepi,
    "multiplicative_order": numbers_only("n_order", S.n_order), "jacobi_symbol": numbers_only("jacobi_symbol", S.jacobi_symbol), "fibonacci": S.fibonacci, "catalan_number": S.catalan,
    "stirling2": numbers_only("stirling", lambda n, k: stirling(n, k)), "stirling1": numbers_only("stirling", lambda n, k: stirling(n, k, kind=1, signed=True)), "partition_count": S.partition, "bell_number": S.bell,
    "xor": S.Xor, "implies": S.Implies, "iff": S.Equivalent,
}
READ = {"Mod": lambda system, x: ["mod", *map(system.read, x.args)], "Xor": lambda system, x: ["xor", *map(system.read, x.args)], "Implies": lambda system, x: ["implies", *map(system.read, x.args)],
        "catalan": lambda system, x: ["catalan_number", system.read(x.args[0])]}


def formula(e):
    """A formula of logic whose letters stand for true and false."""
    return isinstance(e, (S.Symbol, BooleanFunction)) and not e.atoms(S.Rel)


def equal_to_zero(e):
    return e.lhs - e.rhs if isinstance(e, S.Eq) else e


def differences(system, step, results):
    """Left minus right. `Eq` would already say False for 6 x = 1 with a whole number x, which has a solution modulo 7."""
    return [system.build(["subtract", *e[1:]], results) for e in step["equations"][1:]]


def allowed(system, solution):
    """Do numbers fit what the symbols say about themselves?"""
    return all(x.is_number is not True or all(getattr(x, f"is_{fact}") is not False for fact, holds in u.assumptions0.items() if holds and fact in ("positive", "negative", "nonnegative", "nonzero")) for u, x in solution.items())


def signed(symbols):
    return any(u.is_nonnegative or u.is_positive or u.is_negative or u.is_nonzero for u in symbols)


def solve(system, step, results):
    unknowns = system.build(step["unknowns"], results)
    equations = system.build(step["equations"], results)
    if all(map(formula, equations)):
        found = [m for m in S.satisfiable(S.And(*equations), all_models=True) if m is not False]
        return found, {"kind": "solutions", "cases": [{"solutions": [{u.name: system.read(m.get(u, u)) for u in unknowns} for m in found], "complete": True}]}
    if len(unknowns) == 1 and unknowns[0].is_real and any(isinstance(e, BooleanFunction) for e in equations):
        region = S.And(*equations).as_set()
        return region, {"kind": "solutions", "cases": [{"region": system.read(region.as_relational(unknowns[0])), "solutions": [], "complete": True}]}
    if len(unknowns) > 1 and len(equations) == 1 and isinstance(equations[0], S.Eq) and all(u.is_integer for u in unknowns) and equations[0].free_symbols <= set(unknowns):
        return whole(system, equations[0], unknowns)
    if len(unknowns) == len(equations) == 1 and unknowns[0].is_real and isinstance(equations[0], S.Eq):
        return intervals(system, equations[0], unknowns[0])
    return None


def intervals(system, equation, x):
    """`solve` says itself when the solutions fill an interval, which it can't represent. `solveset` can."""
    try:
        S.solve(equation, x, dict=True)
    except NotImplementedError as error:
        if "interval" in str(error) and not (found := S.solveset(equation, x, S.Reals)).has(S.ConditionSet):
            return found, {"kind": "solutions", "cases": [{"region": system.read(found.as_relational(x)), "solutions": [], "complete": True}]}
    return None


def whole(system, equation, unknowns):
    """`diophantine` doesn't look at signs: single solutions that break them are left out; a family that holds some can't be cut down."""
    try:
        found = S.diophantine(equal_to_zero(equation), syms=unknowns, permute=True)
    except (NotImplementedError, TypeError) as error:
        return None, {"kind": "none", "why": f"unsolved: {error}"[:200]}
    case = {"solutions": [], "families": [], "complete": True}
    for row in map(lambda r: dict(zip(unknowns, r)), found):
        letters = sorted(set().union(*(x.free_symbols for x in row.values())), key=str)
        element = {u.name: system.read(x) for u, x in row.items()}
        if letters and signed(unknowns):
            return found, {"kind": "none", "why": f"unsolved: diophantine gives a family without regard to the signs: {found}"[:300]}
        if letters:
            case["families"].append({"element": element, "parameters": {t.name: "integer" for t in letters}})
        elif allowed(system, row):
            case["solutions"].append(element)
    return found, {"kind": "solutions", "cases": [case]}


def solve_mod(system, step, results):
    unknowns, equations = system.build(step["unknowns"], results), differences(system, step, results)
    if len(unknowns) != 1 or len(equations) != 1:
        raise NotOffered("several equations modulo a number: polynomial_congruence takes one with one unknown", "https://docs.sympy.org/latest/modules/ntheory.html")
    found = polynomial_congruence(equations[0], step["modulus"])
    return found, {"kind": "solutions", "cases": [{"solutions": [{unknowns[0].name: int(r)} for r in found], "complete": True}]}


def decide(system, step, results):
    claim = None if step.get("structural") else system.build(step["claim"], results)
    if not formula(claim):
        return None
    verdict = S.satisfiable(S.Not(claim)) is False
    return verdict, {"kind": "truth", "value": verdict}


def groebner(system, step, results):
    order = {"lexicographic": "lex", "graded reverse lexicographic": "grevlex"}[step["order"]]
    basis = S.groebner(differences(system, step, results), *system.build(step["unknowns"], results), order=order)
    return system.value(list(basis.exprs))


def eliminate(system, step, results):
    """The members of a lexicographic Gröbner basis that are free of the variables."""
    equations, away = differences(system, step, results), system.build(step["variables"], results)
    rest = sorted(set().union(*(e.free_symbols for e in equations)) - set(away), key=str)
    left = [e for e in S.groebner(equations, *away, *rest, order="lex").exprs if not e.has(*away)]
    return system.value(left[0] if len(left) == 1 else left)


def coefficient(system, step, results):
    f, x = system.build(step["of"], results), system.symbols[step["variable"]]
    n = system.build(step["power"], results)
    if n.is_Integer:
        return system.value(S.series(f, x, 0, int(n) + 1).removeO().coeff(x, n))
    terms = S.fps(f, x)
    if not hasattr(terms, "ak"):
        return None, {"kind": "none", "why": f"unsolved: {terms}"[:200]}
    k = terms.ak.variables[0]
    if terms.ak.start != 0 or terms.xk.formula != x**k:
        raise NotImplementedError("coefficients of a series that starts later")
    return system.value(terms.ak.formula.subs(k, n))


def group_order(system, step, results):
    return system.value(PermutationGroup(*(Permutation([int(k) - 1 for k in g]) for g in system.build(step["generators"], results))).order())


def recurrence(system, step, results):
    if len(step["functions"]) > 1 or len(step["equations"]) > 2:
        raise NotOffered("recurrences for several sequences: rsolve takes one equation for one", "https://docs.sympy.org/latest/modules/solvers/solvers.html")
    name, n = step["functions"][0], system.symbols[step["variable"]]
    y = system.functions[name]
    equation = equal_to_zero(system.build(step["equations"], results)[0])
    start = {y(system.build(at, results)): system.build(v, results) for _, _, at, v in step.get("initial", [])}
    found = S.rsolve(equation, y(n), start or None)
    if found is None:
        return None, {"kind": "none", "why": "unsolved: rsolve gives None"}
    return found, {"kind": "solutions", "cases": [{"solutions": [{name: system.read(found)}], "complete": True}]}


def optimum(one, linear):
    """`lpmax` and `lpmin` for linear problems, `maximum` and `minimum` for one real unknown; `solveset` then finds the place."""
    def run(system, step, results):
        f, names, conditions = (system.build(step[k], results) for k in ("of", "variables", "constraints"))
        straight = lambda e: e.is_polynomial(*names) and S.Poly(e, *names).total_degree() <= 1
        if conditions and all(u.is_integer is not True for u in names) and straight(f) and all(isinstance(c, (S.Eq, S.Le, S.Ge)) and straight(c.lhs - c.rhs) for c in conditions):
            best, place = linear(f, conditions)
            return system.value([best, [place.get(u, S.Integer(0)) for u in names]])
        if len(names) > 1:
            raise NotOffered("optimization with several unknowns, unless it is linear", "https://docs.sympy.org/latest/modules/calculus/index.html: maximum takes one symbol")
        x = names[0]
        if x.is_integer:
            raise NotOffered("optimization over whole numbers", "https://docs.sympy.org/latest/modules/calculus/index.html: the domain is a part of the real numbers")
        region = S.Reals
        for c in conditions:
            region = region.intersect(S.solveset(c, x, S.Reals))
        best = one(f, x, region)
        places = S.solveset(S.Eq(f, best), x, region)
        if places is S.S.EmptySet:
            return system.value([best, S.false])
        try:
            return system.value([best, [next(iter(places))]])
        except (TypeError, StopIteration, NotImplementedError):
            return system.value([best])
    return run


def eigenvectors(system, step, results):
    return system.value([[v, [list(x) for x in vectors]] for v, _, vectors in system.build(step["of"], results).eigenvects()])


def extension(system, step, results):
    return {k: system.build(step[k], results) if k == "extension" else step[k] for k in ("extension", "modulus") if k in step}


def on(f, *fields):
    """A function of the value of `of` and of further fields."""
    return lambda system, step, results: system.value(f(system.build(step["of"], results), *(system.build(step[k], results) for k in fields)))


def factor(system, step, results):
    return system.value(S.factor(system.build(step["of"], results), **extension(system, step, results))) if "extension" in step or "modulus" in step else None


def lacks(what, where):
    """An entry for something that SymPy doesn't have."""
    def refuse(*_):
        raise NotOffered(what, where)
    return refuse


OPERATIONS = {
    "exists": lacks("quantifiers", "https://docs.sympy.org/latest/modules/logic.html"), "for_all": lacks("quantifiers", "https://docs.sympy.org/latest/modules/logic.html"), "count_solutions": lacks("counting solutions", "https://docs.sympy.org/latest/modules/solvers/diophantine.html"),
    "continued_fraction": lacks("continued fractions of rational functions", "https://docs.sympy.org/latest/modules/ntheory.html: of numbers"),
    "solve": solve, "solve_mod": solve_mod, "decide": decide, "groebner_basis": groebner, "eliminate": eliminate, "coefficient": coefficient, "group_order": group_order, "solve_recurrence": recurrence,
    "minimize": optimum(minimum, lpmin), "maximize": optimum(maximum, lpmax), "eigenvectors": eigenvectors, "factor": factor,
    "partial_fractions": lambda system, step, results: system.value(S.apart(system.build(step["of"], results), system.symbols[step["variable"]], **extension(system, step, results))),
    "factor_integer": lambda system, step, results: system.value([[p, k] for p, k in S.factorint(system.build(step["of"], results)).items()]),
    "nullspace": on(lambda m: [list(v) for v in m.nullspace()]), "rank": on(lambda m: m.rank()), "pseudoinverse": on(lambda m: m.pinv()), "least_squares": on(lambda m, b: m.solve_least_squares(S.Matrix(b)), "right"),
    "jordan_form": on(lambda m: list(m.jordan_form())), "qr_decomposition": on(lambda m: list(m.QRdecomposition())), "cholesky": on(lambda m: m.cholesky()), "matrix_exponential": on(lambda m: m.exp()),
    "matrix_power": on(lambda m, n: m**n, "exponent"), "matrix_square_root": on(lambda m: m ** S.Rational(1, 2)), "characteristic_polynomial": on(lambda m, x: m.charpoly(x).as_expr(), "variable"),
    "minimal_polynomial": on(lambda a, x: S.minimal_polynomial(a, x), "variable"), "polynomial_gcd": on(lambda p: S.gcd_list(p)), "polynomial_division": on(lambda f, g, x: list(S.div(f, g, x)), "by", "variable"),
    "discriminant": on(S.discriminant, "variable"), "simplify_logic": on(lambda f: S.simplify_logic(f)), "conjunctive_form": on(lambda f: S.to_cnf(f)),
}

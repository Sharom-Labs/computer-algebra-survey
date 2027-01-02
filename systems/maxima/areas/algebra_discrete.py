"""Equations, algebra, logic, integers, recurrences, and optimization."""

from adapter_parts import MANUAL, free, unsolved
from area_files import NotOffered
from convert import ATOM
from expressions import walk
from possible import possible, unnamed

HEADS = {"gcd": "gcd", "lcm": "lcm", "mod": "mod", "power_mod": "power_mod", "inverse_mod": "inv_mod", "totient": "totient", "is_prime": "primep", "next_prime": "next_prime", "multiplicative_order": "zn_order", "jacobi_symbol": "jacobi",
         "fibonacci": "fib", "stirling2": "stirling2", "stirling1": "stirling1", "partition_count": "num_partitions", "bell_number": "belln"}
WRITE = {
    "divisor_sum": lambda w, a: f"divsum({w(a[1])}, {w(a[0])})",
    "xor": lambda w, a: f"({' xor '.join(w(x, ATOM) for x in a)})", "implies": lambda w, a: f"({w(a[0], ATOM)} implies {w(a[1], ATOM)})", "iff": lambda w, a: f"({w(a[0], ATOM)} eq {w(a[1], ATOM)})",
    "subscript": lambda w, a: f"{w(a[0])}[{w(a[1])}]",
}
READ = {"implies": lambda r, a: ["implies", *map(r, a)], "eq": lambda r, a: ["iff", *map(r, a)], "xor": lambda r, a: ["xor", *map(r, a)]}
RELATION = {"MEQUAL": "eq", "MLESSP": "lt", "MLEQP": "le", "MGREATERP": "gt", "MGEQP": "ge"}


def boolean(job):
    return any(d["domain"] == "boolean" for d in job.symbols.values())


def zero(job, e):
    return job.w(["subtract", *e[1:]] if e[2] != 0 else e[1])


def solve(job, s):
    equations, unknowns = s["equations"][1:], s["unknowns"][1:]
    kinds = {job.symbols[u]["domain"] for u in unknowns}
    if "boolean" in kinds:
        raise NotOffered("solving formulas of logic", f"{MANUAL}, and the manual of the package logic")
    if kinds & {"integer", "natural"}:
        raise NotOffered("solving equations in integers", MANUAL)
    if any(e[0] != "eq" for e in equations):
        if any(isinstance(x, list) and x[0] in ("xor", "implies", "iff") for x in walk(s["equations"])):
            raise NotOffered("inequalities joined by other than and, or, and not", f"{MANUAL}, fourier_elim")
        job.load("fourier_elim")
        return f"fourier_elim([{', '.join(job.w(e, 'equal') for e in [*equations, *signs(job, unknowns)])}], {job.w(s['unknowns'])})"
    if job.style == "other":
        job.load("to_poly_solve")
        return f"to_poly_solve({job.w(s['equations'])}, {job.w(s['unknowns'])})"
    one = len(equations) == len(unknowns) == 1
    return f"solve({job.w(equations[0] if one else s['equations'])}, {job.w(unknowns[0] if one else s['unknowns'])})"


def signs(job, unknowns):
    """What the problem says about the sign of the unknowns, as further inequalities"""
    head = {"positive": "gt", "negative": "lt", "nonnegative": "ge", "nonzero": "ne"}
    return [[head[job.symbols[u]["sign"]], u, 0] for u in unknowns if job.symbols[u].get("sign")]


def solved(job, s, out):
    if any(e[0] != "eq" for e in s["equations"][1:]):
        return region(job, s, out)
    tree, unknowns, shown = out["tree"], s["unknowns"][1:], out["text"]
    case = {"solutions": [], "families": [], "complete": not any("solutions will be lost" in x for x in out["said"])}
    rows = []

    def collect(e, conditions):
        """%union([x = 1], %if(condition, [x = 2], %union()))"""
        head = e[0].lstrip("$%") if isinstance(e, list) and isinstance(e[0], str) else ""
        if head == "UNION":
            return all([collect(x, conditions) for x in e[1:]])
        if head == "IF" and len(e) == 4:
            return collect(e[2], [*conditions, job.reader.read(e[1])]) and (e[3] == ["$%UNION"] or collect(e[3], [*conditions, ["not", job.reader.read(e[1])]]))
        if head == "MLIST":
            rows.append((e[1:], conditions))
            return True
        return False
    if isinstance(tree, list) and tree[0] == "MLIST":
        rows = [(x[1:], []) for x in tree[1:]] if all(x[0] == "MLIST" for x in tree[1:] if isinstance(x, list)) else [([x], []) for x in tree[1:]]
    elif not collect(tree, []):
        return unsolved(shown)
    for equations, conditions in rows:
        values = {u: u for u in unknowns}
        for e in equations:
            if not (isinstance(e, list) and e[0] == "MEQUAL" and isinstance(e[1], str)):
                return unsolved(shown)
            values[job.reader.read(e[1])] = job.reader.read(e[2])
        if set(values) != set(unknowns) or any(v != u and any(x in walk(v) for x in unknowns if values[x] != x) for u, v in values.items()):
            return unsolved(shown)
        constants = lambda: sorted({x for v in values.values() for x in walk(v) if isinstance(x, str) and x not in job.symbols and x in job.reader.new})
        values = unnamed(values, [x for x in constants() if not x.startswith("Z")])
        new = constants()
        if conditions:
            first = next(iter(values))
            values[first] = ["opaque", "guard", values[first], conditions[0] if len(conditions) == 1 else ["and", *conditions]]
        if new:
            case["families"].append({"element": values, "parameters": {x: "integer" if x.startswith("Z") else "any" for x in new}})
        else:
            case["solutions"].append(values)
    case["solutions"], note = possible(case["solutions"], job.symbols if s["operation"] == "solve" else {}, "Maxima")
    return {"kind": "solutions", "cases": [case], **note}


def region(job, s, out):
    tree, unknowns = out["tree"], s["unknowns"][1:]
    if tree in ("$EMPTYSET", "$UNIVERSALSET"):
        return {"kind": "solutions", "cases": [{"region": ["const", "true" if tree == "$UNIVERSALSET" else "false"], "solutions": [], "complete": True}]}

    def simple(c):
        """A bound for one unknown alone on a side"""
        return isinstance(c, list) and c[0] in RELATION and any(job.reader.read(a) in unknowns and job.reader.read(a) not in list(walk(job.reader.read(b))) for a, b in (c[1:], c[:0:-1]))

    parts = tree[1:] if tree[0] == "MOR" else [tree]
    if not all(p[0] == "MLIST" and all(map(simple, p[1:])) for p in parts):
        return unsolved(out["text"])
    read = [["and", *map(job.reader.read, p[1:])] if len(p) > 2 else job.reader.read(p[1]) for p in parts]
    return {"kind": "solutions", "cases": [{"region": ["or", *read] if len(read) > 1 else read[0], "solutions": [], "complete": True}]}


def numerically(job, s):
    job.load("mnewton")
    return f"mnewton([{', '.join(zero(job, e) for e in s['equations'][1:])}], {job.w(s['unknowns'])}, {job.w(s['start'])})"


def decide(job, s):
    if boolean(job) and not s.get("structural"):
        job.load("logic")
        return f"logic_equiv({job.w(s['claim'])}, true)"


def factor(job, s):
    if "modulus" in s:
        return f"block([modulus: {s['modulus']}], factor({job.w(s['of'])}))"
    if "extension" in s:
        root = s["extension"][1:] if s["extension"][0] == "list" else [s["extension"]]
        if root == [["const", "i"]]:
            return f"gfactor({job.w(s['of'])})"
        if len(root) == 1 and root[0][0] == "sqrt" and isinstance(root[0][1], int):  # factor takes the polynomial whose root is the new number
            return f"subst(a_1 = {job.w(root[0])}, factor({job.w(s['of'])}, a_1^2 - {root[0][1]}))"
        raise NotOffered("factoring with several roots as coefficients", f"{MANUAL}, factor: with one polynomial p for one new number")


def linear(e, names):
    """Of first degree in the names, with numbers and other symbols as coefficients?"""
    if not free(e, names):
        return True
    if isinstance(e, str):
        return True
    head, *a = e
    if head in ("add", "subtract", "negate", "lt", "le", "gt", "ge", "eq"):
        return all(linear(x, names) for x in a)
    if head == "multiply":
        return sum(bool(free(x, names)) for x in a) == 1 and all(linear(x, names) for x in a)
    return head == "divide" and not free(a[1], names) and linear(a[0], names)


def optimum(name):
    def call(job, s):
        variables = s["variables"][1:] if s["variables"][0] == "list" else s["variables"]
        conditions = s.get("constraints", ["list"])[1:] if "constraints" in s else s.get("subject_to", [])
        conditions = [x for c in conditions for x in (c[1:] if c[0] == "and" else [c])]
        if any(job.symbols[v]["domain"] in ("integer", "natural") for v in variables) or not all(linear(e, variables) for e in [s["of"], *conditions]):
            raise NotOffered("exact minima of functions that aren't linear", f"{MANUAL}: minimize_lp is for linear functions, and lbfgs, cobyla, and nelder_mead are numerical")
        job.load("simplex")
        found = f"{name}({job.w(s['of'])}, [{', '.join(job.w(c) for c in [*conditions, *signs(job, variables)])}])"
        return found if "constraints" in s else f"first({found})"
    return call


def optimal(job, s, out):
    tree = out["tree"]
    if isinstance(tree, list) and tree[0] == "String":
        return {"kind": "none", "why": f"unsolved: {out['text'][:200]}"}
    if "constraints" not in s:
        return None
    places = {job.reader.read(e[1]): job.reader.read(e[2]) for e in tree[2][1:]}
    return {"kind": "value", "value": ["list", job.reader.read(tree[1]), ["list", *(places.get(v, 0) for v in s["variables"][1:])]]}


def subscripts(e, functions):
    """a(n) as a[n], which is how solve_rec takes an unknown sequence"""
    if not isinstance(e, list) or e[0] in ("const", "decimal"):
        return e
    if e[0] == "call" and e[1] in functions:
        return ["subscript", e[1], *(subscripts(x, functions) for x in e[2:])]
    return [e[0], *(subscripts(x, functions) for x in e[1:])]


def recurrence(job, s):
    if len(s["functions"]) > 1 or len(s["equations"]) > 2:
        raise NotOffered("systems of recurrences", f"{MANUAL}, solve_rec: one equation for one sequence")
    job.load("solve_rec")
    f, n = s["functions"][0], job.name(s)
    start = "".join(f", {job.names.there[f]}[{job.w(at)}] = {job.w(v)}" for _, _, at, v in s.get("initial", []))
    return f"solve_rec({job.w(subscripts(s['equations'][1], s['functions']))}, {job.names.there[f]}[{n}]{start})"


def sequence(job, s, out):
    tree = out["tree"]
    if not isinstance(tree, list) or tree[0] != "MEQUAL" or any(x == ["call", s["functions"][0], s["variable"]] for x in walk(job.reader.read(tree[2]))):
        return unsolved(out["text"])
    return {"kind": "solutions", "cases": [{"solutions": [{s["functions"][0]: job.reader.read(tree[2])}], "complete": True}]}


def eigenvectors(job, s, out):
    """[[values, how often], [vectors of the first, ...]] -> pairs of a value and its vectors"""
    (_, values, _), vectors = out["tree"][1], out["tree"][2]
    return {"kind": "value", "value": ["list", *(["list", job.reader.read(v), job.reader.read(rows)] for v, rows in zip(values[1:], vectors[1:]))]}


def nullspace(job, s, out):
    return {"kind": "value", "value": ["list", *(["list", *(job.reader.read(row[1]) for row in column[1:])] for column in out["tree"][1:])]}


def logic(function):
    def call(job, s):
        job.load("logic")
        return f"{function}({job.w(s['of'])})"
    return call


def with_package(package, form):
    def call(job, s):
        job.load(package)
        return form.format(**{k: job.w(v) for k, v in s.items() if k not in ("name", "operation")})
    return call


def groebner(job, s):
    job.load("grobner")
    order = {"lexicographic": "lex", "graded reverse lexicographic": "grevlex"}[s["order"]]
    return f"block([poly_monomial_order: '{order}], poly_reduced_grobner([{', '.join(zero(job, e) if e[0] == 'eq' else job.w(e) for e in s['equations'][1:])}], {job.w(s['unknowns'])}))"


def eliminate(job, s):
    return f"eliminate({job.w(s['equations'])}, {job.w(s['variables'])})"


def eliminated(job, s, out):
    """The expressions are 0."""
    found = [["eq", job.reader.read(e), 0] for e in out["tree"][1:]]
    return {"kind": "value", "value": found[0] if len(found) == 1 else ["and", *found]} if found else None


def continued_fraction(job, s):
    if free(s["of"], job.symbols):
        raise NotOffered("continued fractions of rational functions", f"{MANUAL}, cf: of numbers")
    return f"cf({job.w(s['of'])})"


def coefficient(job, s):
    if not isinstance(s["power"], int):
        raise NotOffered("coefficients whose power is a symbol", f"{MANUAL}, coeff")
    return f"coeff(taylor({job.w(s['of'])}, {job.name(s)}, 0, {s['power']}), {job.name(s)}, {s['power']})"


def partial_fractions(job, s):
    if "extension" in s:
        raise NotOffered("partial fractions with roots as coefficients", f"{MANUAL}, partfrac")
    return f"partfrac({job.w(s['of'])}, {job.name(s)})"


def plain(form):
    return lambda job, s: form.format(**{k: job.w(v) for k, v in s.items() if k not in ("name", "operation")})


def absent(what, where=MANUAL):
    """An operation that the list of Maxima's functions doesn't have."""
    def refuse(job, s):
        raise NotOffered(what, where)
    return refuse


CALLS = {
    "solve": solve, "solve_numerically": numerically, "decide": decide, "factor": factor, "minimize": optimum("minimize_lp"), "maximize": optimum("maximize_lp"), "minimum": optimum("minimize_lp"), "infimum": optimum("minimize_lp"), "maximum": optimum("maximize_lp"),
    "solve_recurrence": recurrence, "simplify_logic": logic("logic_simp"), "conjunctive_form": logic("pcnf"), "groebner_basis": groebner, "eliminate": eliminate, "continued_fraction": continued_fraction, "coefficient": coefficient,
    "partial_fractions": partial_fractions,
    "solve_mod": absent("solving equations modulo a number"), "count_solutions": absent("solving equations in integers"), "exists": absent("quantifiers over the reals"), "for_all": absent("quantifiers over the reals"),
    "group_order": absent("groups of permutations"), "minimal_polynomial": absent("the minimal polynomial of a number"), "pseudoinverse": absent("the Moore-Penrose inverse"), "least_squares": absent("exact least squares for a matrix"),
    "qr_decomposition": absent("an exact QR decomposition", f"{MANUAL}: dgeqrf of the package lapack is for floating-point numbers"),
    "factor_integer": plain("ifactors({of})"), "eigenvectors": plain("eigenvectors({of})"), "nullspace": plain("nullspace({of})"), "rank": plain("rank({of})"), "cholesky": plain("cholesky({of})"), "matrix_exponential": plain("matrixexp({of})"),
    "characteristic_polynomial": plain("charpoly({of}, {variable})"), "polynomial_division": plain("divide({of}, {by}, {variable})"), "discriminant": plain("poly_discriminant({of}, {variable})"),
    "polynomial_gcd": lambda job, s: f"gcd({', '.join(map(job.w, s['of'][1:]))})" if len(s["of"]) == 3 else f"lreduce(gcd, {job.w(s['of'])})",
    "jordan_form": with_package("diag", "[ModeMatrix({of}, jordan({of})), dispJordan(jordan({of}))]"), "matrix_square_root": with_package("diag", "mat_function(sqrt, {of})"),
    "matrix_power": lambda job, s: f"{job.p(s['of'])}^^{job.p(s['exponent'])}" if isinstance(s["exponent"], int) else with_package("diag", "mat_function(lambda([t_1], t_1^({exponent})), {of})")(job, s),
}


def numbers(job, s, out):
    """mnewton's list of solutions, and [] if it didn't converge"""
    if out["tree"] == ["MLIST"]:
        return unsolved("[]")
    return {**solved(job, {**s, "equations": ["list"]}, out), "claims": []}


ANSWERS = {"solve": solved, "solve_numerically": numbers, "solve_recurrence": sequence, "eigenvectors": eigenvectors, "nullspace": nullspace, "eliminate": eliminated,
           **{op: optimal for op in ("minimize", "maximize", "minimum", "maximum", "infimum")}}

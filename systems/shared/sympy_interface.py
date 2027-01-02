"""The adapter for every package with SymPy's interface. An adapter.py imports what it needs first, then this file."""
from pathlib import Path

import sympy as S
from sympy.core.function import AppliedUndef

import area_files
from expressions import parse

# A file in areas/ may define HEADS {head: function(values) -> object}, READ {class name: function(system, object) -> tree}, and
# OPERATIONS {operation: function(system, step, results) -> (object, answer), or None}. `system.build` and `system.value` do the rest.
TABLES, STEPS, _ = area_files.load(Path(__file__).parent / "areas", ("HEADS", "READ"), ("OPERATIONS",))

NAMES = {"arcsin": "asin", "arccos": "acos", "arctan": "atan", "arccot": "acot", "arsinh": "asinh", "arcosh": "acosh",
         "artanh": "atanh", "abs": "Abs", "heaviside": "Heaviside", "log_gamma": "loggamma", "real_cbrt": "real_root",
         "gamma_upper": "uppergamma", "gamma_lower": "lowergamma", "fresnel_s": "fresnels", "fresnel_c": "fresnelc",
         "min": "Min", "max": "Max", "bessel_j": "besselj", "bessel_y": "bessely", "bessel_i": "besseli", "bessel_k": "besselk",
         "airy_ai": "airyai", "airy_bi": "airybi"}
BACK = {v: k for k, v in NAMES.items()}
CONST = {"pi": S.pi, "e": S.E, "i": S.I, "oo": S.oo, "zoo": S.zoo, "true": S.true, "false": S.false, "euler_gamma": S.EulerGamma}
PDSOLVE = "https://docs.sympy.org/latest/modules/solvers/pde.html"
RELATION = {"eq": S.Eq, "ne": S.Ne, "lt": S.Lt, "le": S.Le, "gt": S.Gt, "ge": S.Ge}


class SymPyInterface:
    version = S.__version__

    def __init__(self, declared, functions, assume, options):
        self.options, self.functions = options, {f: S.Function(f) for f in functions}
        self.symbols = {}
        for name, d in declared.items():
            facts = {}
            if d.get("domain", "complex") in ("real", "integer", "natural"):
                facts["integer" if d["domain"] != "real" else "real"] = True
            if d.get("domain") == "natural":
                facts["nonnegative"] = True
            if d.get("sign"):
                facts[d["sign"]] = True
            self.symbols[name] = S.Symbol(name, **facts)

    def build(self, e, results):
        b = lambda x: self.build(x, results)
        if isinstance(e, int):
            return S.Integer(e)
        if isinstance(e, str):
            return self.symbols[e]
        head, *a = e
        if head == "const":
            return CONST[a[0]]
        if head == "decimal":
            return S.Float(a[0]) if self.options.get("decimals") == "float" else S.Rational(a[0])
        if head == "ref":
            return results[a[0]]
        if head == "call":
            return self.functions[a[0]](*map(b, a[1:]))
        if head == "piecewise":
            return S.Piecewise(*((b(p[1]), b(p[2])) for p in a))
        if head == "list":
            return [b(x) for x in a]
        if head == "matrix":
            return S.Matrix([[b(x) for x in row[1:]] for row in a])
        if head == "derivative":
            return S.diff(b(a[0]), b(a[1]), a[2])
        if head == "integral":
            return S.integrate(b(a[0]), b(a[1]) if len(a) == 2 else tuple(map(b, a[1:])))
        if head == "sum":
            return S.summation(b(a[0]), tuple(map(b, a[1:])))
        if head == "at":
            return b(a[0]).subs(b(a[1]), b(a[2]))
        v = [b(x) for x in a]
        if head in RELATION:
            return RELATION[head](*v)
        if head == "add":
            return sum(v[1:], v[0])
        if head == "multiply":
            r = v[0]
            for x in v[1:]:
                r = r * x
            return r
        if head in TABLES["HEADS"]:
            return TABLES["HEADS"][head](*v)
        plain = {"subtract": lambda: v[0] - v[1], "negate": lambda: -v[0], "divide": lambda: v[0] / v[1], "power": lambda: v[0] ** v[1],
                 "and": lambda: S.And(*v), "or": lambda: S.Or(*v), "not": lambda: S.Not(v[0]),
                 "real_cbrt": lambda: S.real_root(v[0], 3), "lambert_w": lambda: S.LambertW(v[1], v[0])}
        return plain[head]() if head in plain else getattr(S, NAMES.get(head, head))(*v)

    def read(self, x):
        """SymPy object -> neutral tree."""
        r = self.read
        if isinstance(x, (list, tuple, S.Tuple)):
            return ["list", *map(r, x)]
        if isinstance(x, S.MatrixBase):
            return ["matrix", *(["list", *(r(x[i, j]) for j in range(x.cols))] for i in range(x.rows))]
        for name, c in CONST.items():
            if x is c or (type(x) is type(c) and x == c):
                return ["const", name]
        if x is True or x is False:
            return ["const", str(x).lower()]
        if x is S.nan:
            return ["opaque", "nan"]
        x = S.sympify(x)
        if x == -S.oo:
            return ["negate", ["const", "oo"]]
        if x.is_Integer:
            return int(x)
        if x.is_Rational:
            return ["divide", int(x.p), int(x.q)]
        if x.is_Float:
            return ["decimal", format(x, ".30f") if abs(x) > 1e-5 else str(x)] if x >= 0 else ["negate", r(-x)]
        if x.is_Symbol:
            return x.name
        name, a = x.func.__name__, x.args
        if name in TABLES["READ"]:
            return TABLES["READ"][name](self, x)
        if name in ("Add", "Mul"):
            return ["add" if name == "Add" else "multiply", *map(r, a)]
        if name == "Pow":
            return ["power", r(a[0]), r(a[1])]
        rel = {"Equality": "eq", "Unequality": "ne", "StrictLessThan": "lt", "LessThan": "le", "StrictGreaterThan": "gt", "GreaterThan": "ge",
               "And": "and", "Or": "or", "Not": "not"}
        if name in rel:
            return [rel[name], *map(r, a)]
        if name in self.functions or isinstance(x, AppliedUndef):  # also the arbitrary functions of pdsolve
            return ["call", name, *map(r, a)]
        if name == "Piecewise":
            return ["piecewise", *(["list", r(p[0]), r(p[1])] for p in a)]
        if name == "LambertW":
            return ["lambert_w", r(a[1]) if len(a) > 1 else 0, r(a[0])]
        if name == "Integral":
            if len(a) != 2:
                return ["opaque", "Integral", str(x)]
            return ["integral", r(a[0]), *map(r, a[1])]
        if name in ("Sum", "Product") and len(a) == 2:
            return [name.lower(), r(a[0]), *map(r, a[1])]
        if name == "Derivative":
            return ["derivative", r(a[0]), r(a[1][0]), int(a[1][1])]
        if name == "Limit":
            return ["limit", r(a[0]), r(a[1]), r(a[2])]
        if name == "Order":
            return ["opaque", "Order"]
        if name == "ComplexRootOf":
            return ["root_of", r(a[0]), r(x.poly.gen), int(x.index)]
        if name == "Subs":
            return ["at", r(a[0]), r(a[1][0]), r(a[2][0])]
        name = BACK.get(name, name)
        from expressions import HEADS
        return [name, *map(r, a)] if name in HEADS or name in NAMES else ["opaque", name, *map(r, a)]

    def value(self, x):
        if isinstance(x, S.Basic) and x.has(S.exp_polar):
            x = S.unpolarify(x)  # the documented way from exp_polar back to ordinary numbers
        return x, {"kind": "value", "value": self.read(x)}

    def region(self, s, x):
        """A subset of the reals as a condition on x."""
        rel = s.as_relational(x) if hasattr(s, "as_relational") else s
        return self.read(rel)

    def run(self, step, results):
        op = step["operation"]
        if done := area_files.first(STEPS["OPERATIONS"].get(op, []), self, step, results):
            return done
        g = lambda key, default=None: self.build(step[key], results) if key in step else default
        if op == "integrate":
            x = g("variable")
            return self.value(S.integrate(g("of"), (x, g("from"), g("to")) if "from" in step else x))
        if op == "limit":
            side = {"both": "+-", "left": "-", "right": "+"}[step.get("side", "both")]
            to = g("to")
            r = S.limit(g("of"), g("variable"), to, side if to.is_finite else "+")
            if isinstance(r, S.AccumBounds):
                return r, {"kind": "none", "why": f"the limit does not exist ({r})"}
            return self.value(r)
        if op == "sum":
            return self.value(S.summation(g("of"), (g("variable"), g("from"), g("to"))))
        if op in ("simplify", "expand", "factor", "trigsimp"):
            return self.value(getattr(S, op)(g("of")))
        if op == "differentiate":
            return self.value(S.diff(g("of"), g("variable"), step.get("order", 1)))
        if op == "compute":
            return self.value(g("of"))
        if op == "substitute":
            return self.value(g("of").subs([(self.build(a, results), self.build(b, results)) for a, b in step["replace"]]).doit())
        if op == "series":
            return self.value(S.series(g("of"), g("variable"), g("at"), step["order"]).removeO())
        if op == "decide":
            if step.get("structural"):
                left, right = (self.build(x, results) for x in step["claim"][1:])
                return None, {"kind": "truth", "value": bool(left == right)}
            claim = g("claim")
            if isinstance(claim, S.Eq):
                verdict = S.simplify(claim.lhs - claim.rhs)
                verdict = True if verdict == 0 else verdict.is_zero
                if verdict is None:  # the tutorial's second way: numbers at random points can refute a claim
                    verdict = claim.lhs.equals(claim.rhs)
            else:
                verdict = S.simplify(claim)
                verdict = bool(verdict) if verdict in (S.true, S.false) else None
            return verdict, {"kind": "truth", "value": verdict} if verdict is not None else {"kind": "none", "why": "can't decide"}
        if op in ("determinant", "inverse"):
            m = g("of")
            return self.value(m.det() if op == "determinant" else m.inv())
        if op == "eigenvalues":
            values = [v for v, n in g("of").eigenvals().items() for _ in range(n)]
            return values, {"kind": "values", "values": [self.read(v) for v in values]}
        if op == "solve":
            return self.solve(g("equations"), g("unknowns"), step)
        if op == "solve_numerically":
            unknowns, start = g("unknowns"), g("start")
            eqs = [e.lhs - e.rhs for e in g("equations")]
            r = S.nsolve(eqs, unknowns, start) if len(eqs) > 1 else [S.nsolve(eqs[0], unknowns[0], start[0])]
            return r, {"kind": "solutions", "cases": [{"solutions": [{u.name: self.read(v) for u, v in zip(unknowns, r)}], "complete": False}]}
        if op == "solve_ode":
            return self.ode(step, results, g)
        if op == "solve_pde":
            if len(step["equations"]) > 2 or len(step["functions"]) > 1:
                raise area_files.NotOffered("several equations or several unknown functions: pdsolve takes one equation for one function", PDSOLVE)
            if "conditions" in step:
                raise area_files.NotOffered("start or boundary conditions: pdsolve takes none", PDSOLVE)
            u = self.functions[step["functions"][0]](*(self.symbols[v] for v in step["variables"]))
            r = S.pdsolve(g("equations")[0], u)
            return r, {"kind": "solutions", "cases": [{"solutions": [{step["functions"][0]: self.read(r.rhs)}], "complete": True}]}
        raise NotImplementedError(op)

    def solve(self, equations, unknowns, step):
        names = [u.name for u in unknowns]
        if any(not isinstance(e, S.Eq) and e not in (S.true, S.false) for e in equations):
            r = S.reduce_inequalities(equations, unknowns)
            return r, {"kind": "solutions", "cases": [{"region": self.read(r), "solutions": [], "complete": True}]}
        if self.options.get("all_solutions"):
            x = unknowns[0]
            domain = S.S.Reals if x.is_real else S.S.Complexes
            r = S.solveset(equations[0], x, domain)
            case = {"solutions": [], "families": [], "complete": True}
            for part in r.args if isinstance(r, S.Union) else [r]:
                if isinstance(part, S.FiniteSet):
                    case["solutions"] += [{x.name: self.read(v)} for v in part]
                elif isinstance(part, S.ImageSet):
                    n = part.lamda.variables[0]
                    base = {S.S.Integers: "integer"}.get(part.base_sets[0], "opaque")
                    case["families"].append({"element": {x.name: self.read(part.lamda.expr)}, "parameters": {n.name: base}})
                elif part is not S.S.EmptySet:
                    return r, {"kind": "none", "why": f"unsolved: {part}"[:200]}
            return r, {"kind": "solutions", "cases": [case]}
        try:
            # one equation is given as it is, not as a list: the documentation's form, and the list form loses some solutions
            r = S.solve(equations[0], unknowns[0], dict=True) if len(equations) == len(unknowns) == 1 else S.solve(equations, unknowns, dict=True)
        except NotImplementedError as error:
            return None, {"kind": "none", "why": f"unsolved: {error}"[:200]}
        solutions = []
        for s in r:
            row = {u.name: self.read(s.get(u, u)) for u in unknowns}
            solutions.append(row)
        return r, {"kind": "solutions", "cases": [{"solutions": solutions, "complete": True}]}

    def ode(self, step, results, g):
        t = g("variable")
        functions = [self.functions[f](t) for f in step["functions"]]
        initial = {}
        for f, order, point, val in step.get("initial", []):
            p = self.build(point, results)
            y = self.functions[f]
            initial[y(p) if order == 0 else y(t).diff(t, order).subs(t, p)] = self.build(val, results)
        eqs = g("equations")
        r = S.dsolve(eqs if len(eqs) > 1 else eqs[0], functions if len(functions) > 1 else functions[0], **({"ics": initial} if initial else {}))
        r = r if isinstance(r, list) else [r]
        solutions, implicit, row = [], [], {}
        for s in r:
            name = s.lhs.func.__name__
            if s.lhs in functions and not s.rhs.has(s.lhs):
                if len(functions) > 1:
                    row[name] = self.read(s.rhs)
                else:
                    solutions.append({name: self.read(s.rhs)})
            else:
                implicit.append(self.read(s))
        if row:
            solutions.append(row)
        return r, {"kind": "solutions", "cases": [{"solutions": solutions, "implicit": implicit, "complete": True}]}


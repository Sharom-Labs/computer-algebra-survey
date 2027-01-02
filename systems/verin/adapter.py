"""Runs a job with Verin's Python package. Answers are read from Verin's one-line text form."""
import re
from pathlib import Path

import area_files
import verin as V
from expressions import heads, parse, walk
from verin import Expression, special

from worker import main

# A file in areas/ may define HEADS {head: function(values) -> object}, READ {name in Verin's text: function(arguments) -> tree},
# and OPERATIONS {operation: function(system, step, results) -> (object, answer), or None}.
TABLES, STEPS, _ = area_files.load(Path(__file__).parent / "areas", ("HEADS", "READ"), ("OPERATIONS",))
ALPHABET = "abcdfghjklmnopqrstuvwxyz"
SPECIAL = {"gamma": "gamma_function", "erf": "error_function", "erfc": "complementary_error_function", "erfi": "imaginary_error_function",
           "Ei": "exponential_integral", "Si": "sine_integral", "Ci": "cosine_integral", "li": "logarithmic_integral",
           "log_gamma": "log_gamma", "zeta": "zeta_function", "polylog": "polylog", "polygamma": "polygamma"}
RELATION = {"eq": "equal_to", "ne": "not_equal_to", "lt": "less_than", "le": "less_than_or_equal_to", "gt": "greater_than", "ge": "greater_than_or_equal_to"}


def domain(d):
    kind, sign = d.get("domain", "complex"), d.get("sign")
    if kind == "real":
        return {"positive": V.PositiveReals, "negative": V.NegativeReals, "nonnegative": V.NonnegativeReals}.get(sign, V.Reals)
    return {"complex": V.Complexes, "integer": V.Integers, "natural": V.Naturals}[kind]


class Verin:
    version = "b5702186f"  # no release yet: the commit that system.json names
    letters = iter("qwvkj" * 1000)  # a new letter for each job in one process, because a name keeps its domain

    def __init__(self, declared, functions, assume, options):
        self.options = options
        self.declared, self.symbols, self.back, self.facts, self.letter = declared, {}, {}, [], next(Verin.letters)
        # Plain two-letter names, so that printing never turns part of a name into a subscript.
        for k, (name, d) in enumerate(declared.items()):
            alias = self.letter + ALPHABET[k % 24] + "q" * (k // 24)
            self.back[alias] = name
            if d["domain"] == "boolean":  # Verin has no symbols for truth values
                self.symbols[name] = None
                continue
            self.symbols[name] = V.Symbol(alias, domain=domain(d))
            sign = d.get("sign")
            if sign == "nonzero":
                self.facts.append(self.symbols[name].not_equal_to(0))
            elif sign and d["domain"] != "real":
                self.facts.append({"positive": self.symbols[name].greater_than(0), "nonnegative": self.symbols[name].greater_than_or_equal_to(0)}[sign])
        self.functions = {}
        for k, f in enumerate(functions):
            alias = "u" + ALPHABET[k]
            self.functions[f] = V.Function(alias)
            self.back[alias] = f
        self.facts += [self.build(a, {}) for a in assume]

    def build(self, e, results):
        b = lambda x: self.build(x, results)
        if isinstance(e, int):
            return V.Integer(e)
        if isinstance(e, str):
            if self.symbols[e] is None:
                raise area_files.NotOffered("symbols for true or false", "no such domain in the package at this commit")
            return self.symbols[e]
        head, *a = e
        if head == "const" and a[0] in ("zoo", "euler_gamma"):
            raise NotImplementedError(f"the constant {a[0]}")
        if head == "const":
            return {"pi": V.pi, "e": V.E, "i": V.I, "oo": V.infinity, "true": V.Condition.true, "false": V.Condition.false}[a[0]]
        if head == "decimal":
            return V.exact(a[0])
        if head == "ref":
            return results[a[0]]
        if head == "call":
            return self.functions[a[0]](*map(b, a[1:]))
        if head == "piecewise":
            last = a[-1][2] == ["const", "true"]
            return V.Piecewise(*((b(p[1]), b(p[2])) for p in (a[:-1] if last else a)), **({"otherwise": b(a[-1][1])} if last else {}))
        if head == "list":
            return [b(x) for x in a]
        if head == "matrix":
            return V.Matrix([[b(x) for x in row[1:]] for row in a])
        if head == "derivative":
            return b(a[0]).derivative(b(a[1]), a[2])
        if head == "integral":
            return b(a[0]).integrate(b(a[1]), **({"over": (b(a[2]), b(a[3]))} if len(a) == 4 else {}))
        if head in ("sum", "product"):
            return getattr(b(a[0]), head)(b(a[1]), over=(b(a[2]), b(a[3])))
        if head == "at":
            return b(a[0]).substitute({b(a[1]): b(a[2])})
        v = [b(x) for x in a]
        if head in RELATION:
            return getattr(v[0], RELATION[head])(v[1])
        if head in ("add", "multiply", "and", "or"):
            r = v[0]
            for x in v[1:]:
                r = r + x if head == "add" else r * x if head == "multiply" else r & x if head == "and" else r | x
            return r
        plain = {"subtract": lambda: v[0] - v[1], "negate": lambda: -v[0], "divide": lambda: v[0] / v[1], "power": lambda: v[0] ** v[1],
                 "not": lambda: ~v[0], "abs": lambda: abs(v[0]), "re": lambda: v[0].real_part(), "im": lambda: v[0].imaginary_part(),
                 "conjugate": lambda: v[0].conjugate(), "arg": lambda: v[0].phase(), "sign": lambda: v[0].sign(),
                 "lambert_w": lambda: V.lambert_w(v[1], v[0])}
        if head in TABLES["HEADS"]:
            return TABLES["HEADS"][head](*v)
        if head in plain:
            return plain[head]()
        if head in SPECIAL:
            return getattr(special, SPECIAL[head])(*v)
        if hasattr(V, head):
            return getattr(V, head)(*v)
        if head == "factorial":
            return special.gamma_function(v[0] + 1)
        if head in ("max", "min", "floor", "ceiling"):
            raise area_files.NotOffered(f"the function {head}", "no such name in the package at this commit")
        raise NotImplementedError(f"no function {head}")

    def read(self, text):
        tree = parse(str(text), [f for f in self.back if f[0] == "u"], "verin")

        def rename(e):
            if isinstance(e, str):
                return self.back.get(e, e)
            if isinstance(e, int) or e[0] in ("const", "decimal"):
                return e
            if e[0] == "opaque" and e[1] in TABLES["READ"]:
                return TABLES["READ"][e[1]](list(map(rename, e[2:])))
            if e[0] in ("call", "opaque") and isinstance(e[1], str):
                return [e[0], self.back.get(e[1], e[1]), *map(rename, e[2:])]
            return [e[0], *map(rename, e[1:])]
        return rename(tree)

    def finish(self, x):
        """Forces the deferred value and uses the problem's assumptions to drop conditions that hold."""
        if hasattr(x, "evaluate"):
            x = x.evaluate()
        for fact in self.facts:
            if not self.named(fact) <= self.named(x):
                continue  # `assume` would only attach the unrelated condition to the answer
            if isinstance(x, Expression) and type(x).__name__ not in ("Solution", "Matrix", "SeriesExpansion"):
                x = x.assume(fact, refine=True)
        return x

    def named(self, x):
        """The letters of the problem in x, without those that a sum or an integral runs over."""
        free = getattr(x, "free_symbols", None)
        free = free() if callable(free) else free
        return {str(s) for s in free} & set(self.back) if free is not None else set(re.findall(r"[^\W\d_]\w+", str(x))) & set(self.back)

    def value(self, x):
        x = self.finish(x)
        text = str(x)
        return x, {"kind": "value", "value": self.read(text), "text": text}

    def run(self, step, results):
        op = step["operation"]
        if done := area_files.first(STEPS["OPERATIONS"].get(op, []), self, step, results):
            return done
        g = lambda key: self.build(step[key], results) if key in step else None
        if op == "integrate":
            return self.value(g("of").integrate(g("variable"), **({"over": (g("from"), g("to"))} if "from" in step else {})))
        if op == "limit":
            return self.value(g("of").limit(g("variable"), to=g("to"), side=step.get("side", "both")))
        if op == "sum":
            return self.value(g("of").sum(g("variable"), over=(g("from"), g("to"))))
        if op in ("simplify", "expand", "factor", "trigsimp"):
            x = g("of")
            for fact in self.facts:
                if self.named(fact) <= self.named(x):
                    x = x.assume(fact, refine=True)
            return self.value(getattr(x, "simplify" if op == "trigsimp" else op)())
        if op == "differentiate":
            return self.value(g("of").derivative(g("variable"), step.get("order", 1)))
        if op == "compute":
            return self.value(g("of"))
        if op == "substitute":
            of = g("of")
            symbols_only = all(isinstance(a, str) for a, _ in step["replace"])
            return self.value((of.substitute if symbols_only else of.substitute_exact)({self.build(a, results): self.build(b, results) for a, b in step["replace"]}))
        if op == "series":
            # `order` is the first power left out; Verin's up_to is the last one kept.
            return self.value(g("of").series_expansion(g("variable"), at=g("at"), up_to=step["order"] - 1).without_big_o())
        if op == "decide":
            claim = g("claim")
            if step.get("structural"):
                left, right = (self.build(x, results) for x in step["claim"][1:])
                return None, {"kind": "truth", "value": left == right}
            facts = V.Condition.true
            for fact in self.facts:
                facts = facts & fact
            verdict = facts.implies(claim).always() if self.facts else claim.always()
            if verdict is not True and verdict is not False:
                left, right = (self.build(x, results) for x in step["claim"][1:])
                zero = self.finish((left - right).simplify())
                verdict = True if str(zero).split("  (")[0] == "0" else None
            return verdict, {"kind": "truth", "value": verdict} if verdict is not None else {"kind": "none", "why": "Unknown"}
        if op == "determinant":
            return self.value(g("of").det())
        if op == "inverse":
            return self.value(g("of").inverse())
        if op == "eigenvalues":
            m = g("of")
            values = [str(v) for v in m.eigenvalues()[:len(step["of"]) - 1]] if isinstance(step["of"], list) else []
            return values, {"kind": "values", "values": [self.read(v) for v in values]}
        if op == "solve":
            unknowns = g("unknowns")
            system = self.conjunction(g("equations"))
            if self.facts:
                system = system & self.conjunction(self.facts)
            return self.solutions(system.solve(*unknowns), step["unknowns"][1:])
        if op == "solve_ode":
            given = {}
            for f, order, point, val in step.get("initial", []):
                t = self.symbols[step["variable"]]
                y = self.functions[f]
                at = self.build(point, results)
                given[y(t).derivative(t, order).substitute({t: at}) if order else y(at)] = self.build(val, results)
            system = self.conjunction(g("equations"))
            return self.solutions(system.solve(*(self.functions[f] for f in step["functions"]), **({"given": given} if given else {})),
                                  step["functions"], step["variable"])
        if op == "solve_pde":
            system = self.conjunction(g("equations") + (g("conditions") or []))
            return self.solutions(system.solve(*(self.functions[f] for f in step["functions"])), step["functions"], step["variables"])
        raise NotImplementedError(op)

    def conjunction(self, conditions):
        r = conditions[0]
        for c in conditions[1:]:
            r = r & c
        return r

    def solutions(self, s, unknowns, variable=None):
        if hasattr(s, "evaluate"):
            s = s.evaluate()
        cases = []
        for c in s.cases:
            case = {"condition": self.read(c.condition), "solutions": [], "families": [], "complete": True, "text": str(c.solution_set)}
            domains = {str(p): re.search(r"Domain: (.*)", p.describe()).group(1) for p in c.introduced_symbols} if "ImageSet" in case["text"] else {}
            self.parts(["opaque", "solve"] if "∂" in case["text"] and case["text"].startswith("solve(") else self.read(c.solution_set), case, unknowns, variable, domains)
            cases.append(case)
        if all(not c["solutions"] and not c["families"] and not c["complete"] for c in cases):
            return s, {"kind": "none", "why": "unsolved: " + cases[0]["text"][:200]}
        return s, {"kind": "solutions", "cases": cases, **({"claims": ["complete"]} if s.is_complete is True else {})}

    def parts(self, e, case, unknowns, variable, domains):
        def row(v):
            v = v[1:] if isinstance(v, list) and v[0] == "list" and len(unknowns) > 1 else [v]
            out = {}
            for u, x in zip(unknowns, v):
                if variable and isinstance(x, list) and x[:2] == ["opaque", "function"]:
                    x = replace(x[3], x[2], variable)
                out[u] = x
            return out
        name = e[1] if isinstance(e, list) and e[0] == "opaque" else None
        if name == "Interval" and not variable:
            case["families"].append({"element": {unknowns[0]: "_t"}, "parameters": {"_t": e}})
        elif name == "guard":
            case["condition"] = ["and", case["condition"], e[3]]
            self.parts(e[2], case, unknowns, variable, domains)
        elif name == "FiniteSet":
            case["solutions"] += [row(v) for v in e[2:]]
        elif name == "ImageSet":
            params = {p: domains.get(p, "unknown itself") for p in e[3:] if isinstance(p, str)}
            element = row(e[2])
            if params and all(element.get(p) == p for p in params):  # some unknowns may have any value, and the others follow
                case["solutions"].append(element)
            else:
                case["families"].append({"element": element, "parameters": params})
        elif name == "union":
            for x in e[2:]:
                self.parts(x, case, unknowns, variable, domains)
        else:
            case["complete"] = False


def replace(e, old, new):
    if isinstance(e, str):
        return new if e == old else e
    return [e[0], *(replace(x, old, new) for x in e[1:])] if isinstance(e, list) else e


if __name__ == "__main__":
    main(Verin)

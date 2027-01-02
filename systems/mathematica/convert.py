"""The survey's expression trees to Wolfram Language and back. Needs no kernel, so it can be tested alone."""
import re
from fractions import Fraction

CONSTANTS = {"pi": "Pi", "e": "E", "i": "I", "oo": "Infinity", "zoo": "ComplexInfinity", "euler_gamma": "EulerGamma", "true": "True", "false": "False"}
HEADS = {
    "add": "Plus", "multiply": "Times", "power": "Power", "subtract": "Subtract", "divide": "Divide", "negate": "Minus",
    "sqrt": "Sqrt", "real_cbrt": "CubeRoot", "exp": "Exp", "log": "Log", "abs": "Abs", "sign": "Sign", "re": "Re", "im": "Im", "conjugate": "Conjugate", "arg": "Arg",
    "floor": "Floor", "ceiling": "Ceiling", "factorial": "Factorial", "binomial": "Binomial", "gamma": "Gamma", "log_gamma": "LogGamma", "min": "Min", "max": "Max",
    **{f: f.capitalize() for f in "sin cos tan sec csc cot sinh cosh tanh sech csch coth zeta".split()},
    "arcsin": "ArcSin", "arccos": "ArcCos", "arctan": "ArcTan", "arccot": "ArcCot", "arsinh": "ArcSinh", "arcosh": "ArcCosh", "artanh": "ArcTanh",
    "erf": "Erf", "erfc": "Erfc", "erfi": "Erfi", "Ei": "ExpIntegralEi", "Si": "SinIntegral", "Ci": "CosIntegral", "Shi": "SinhIntegral", "Chi": "CoshIntegral", "li": "LogIntegral",
    "heaviside": "HeavisideTheta", "digamma": "PolyGamma", "polygamma": "PolyGamma", "polylog": "PolyLog", "gamma_upper": "Gamma", "lambert_w": "ProductLog",
    "bessel_j": "BesselJ", "bessel_y": "BesselY", "bessel_i": "BesselI", "bessel_k": "BesselK", "fresnel_s": "FresnelS", "fresnel_c": "FresnelC",
    "elliptic_k": "EllipticK", "elliptic_e": "EllipticE", "elliptic_f": "EllipticF", "hyper": "HypergeometricPFQ",
    "eq": "Equal", "ne": "Unequal", "lt": "Less", "le": "LessEqual", "gt": "Greater", "ge": "GreaterEqual", "and": "And", "or": "Or", "not": "Not",
}
BACK = {v: k for k, v in HEADS.items() if k not in ("digamma", "gamma_upper", "subtract", "divide", "negate", "exp", "real_cbrt")}
RELATIONS = ("Equal", "Unequal", "Less", "LessEqual", "Greater", "GreaterEqual")
WRITE, READ = {}, {}  # filled by the areas: {head: function(w, arguments)} and {Wolfram head: function(r, arguments)}
RECIPROCAL = {"ArcSec": "arccos", "ArcCsc": "arcsin", "ArcSech": "arcosh", "ArcCsch": "arsinh", "ArcCoth": "artanh"}  # the same function of 1/x
ONE_ARGUMENT = ("Erf", "Erfc", "Zeta", "EllipticK", "LogGamma", "Factorial", "PolyGamma")


class Names:
    """Safe names for symbols and functions: `x_1` or `E` would mean something else in the language."""

    def __init__(self, symbols, functions):
        self.there = {**{s: f"v{k:02d}" for k, s in enumerate(symbols)}, **{f: f"f{k:02d}" for k, f in enumerate(functions)}}
        self.back = {v: k for k, v in self.there.items()}

    def restore(self, text):
        return re.sub(r"\b[vf]\d\d+\b", lambda m: self.back.get(m[0], m[0]), text)


def write(e, names, exact=True):
    """Tree -> input text, with every argument in brackets, so that precedence never matters."""
    w = lambda x: write(x, names, exact)
    if isinstance(e, int):
        return f"({e})" if e < 0 else str(e)
    if isinstance(e, str):
        return names.there[e]
    head, *a = e
    if head == "const":
        return CONSTANTS[a[0]]
    if head == "decimal":
        if not exact:
            return "(" + a[0].replace("e", "*^").replace("E", "*^") + ")"
        f = Fraction(a[0])
        return f"({f.numerator}/{f.denominator})"
    if head == "ref":
        return f"result{a[0]}"
    if head == "call":
        return f"{names.there[a[0]]}[{', '.join(map(w, a[1:]))}]"
    if head in ("list", "matrix"):
        return "{" + ", ".join(map(w, a)) + "}"
    if head in WRITE:
        return WRITE[head](w, a)
    if head == "piecewise":
        last = a[-1][2] == ["const", "true"]
        pairs = ", ".join("{" + w(p[1]) + ", " + w(p[2]) + "}" for p in (a[:-1] if last else a))
        return f"Piecewise[{{{pairs}}}, {w(a[-1][1]) if last else 'Undefined'}]"
    if head == "derivative":
        return f"D[{w(a[0])}, {{{w(a[1])}, {a[2]}}}]"
    if head == "integral":
        return f"Integrate[{w(a[0])}, {w(a[1])}]" if len(a) == 2 else f"Integrate[{w(a[0])}, {{{w(a[1])}, {w(a[2])}, {w(a[3])}}}]"
    if head in ("sum", "product"):
        return f"{head.capitalize()}[{w(a[0])}, {{{w(a[1])}, {w(a[2])}, {w(a[3])}}}]"
    if head == "at":
        return f"ReplaceAll[{w(a[0])}, {w(a[1])} -> {w(a[2])}]"
    if head == "gamma_lower":
        return f"Gamma[{w(a[0])}, 0, {w(a[1])}]"
    if head == "elliptic_e_incomplete":
        return f"EllipticE[{w(a[0])}, {w(a[1])}]"
    if head not in HEADS:
        raise NotImplementedError(f"no function {head}")
    return f"{HEADS[head]}[{', '.join(map(w, a))}]"


class Reader:
    """The kernel's full form, as nested lists [head, argument, ...], -> tree. What isn't known becomes `opaque`, never a guess."""

    def __init__(self, names):
        self.names = names

    def constant(self, kind, number):
        name = f"{kind}{number}"
        return name + "_" if name in self.names.there else name

    def read(self, e):
        r = self.read
        if isinstance(e, int):
            return e
        if isinstance(e, str):
            if e in self.names.back:
                return self.names.back[e]
            for k, v in CONSTANTS.items():
                if v == e:
                    return ["const", k]
            return {"Degree": ["divide", ["const", "pi"], 180]}.get(e, ["opaque", "undefined" if e in ("Indeterminate", "Undefined") else e])
        head, *a = e
        if isinstance(head, list):
            if isinstance(head[0], list) and head[0][0] == "Derivative" and len(head[0]) == 2 and head[1] in self.names.back and len(a) == 1 and isinstance(a[0], str):
                return ["derivative", ["call", self.names.back[head[1]], r(a[0])], r(a[0]), head[0][1]]
            if head[0] == "Inactive" and len(head) == 2 and head[1] in ("Sum", "Integrate", "Product"):
                return r([head[1], *a])
            if head[0] == ["Derivative", 1] and head[1] == "Abs" and len(a) == 1:  # Abs'[u]: the derivative left undone
                return ["at", ["derivative", ["abs", "t"], "t", 1], "t", r(a[0])]
            if isinstance(head[0], list) and head[0][0] == "Derivative" and isinstance(head[1], str) and head[1] not in self.names.back:
                return ["opaque", "derivative_of", head[1], *head[0][1:], *map(r, a)]  # of a function of the system, left undone
            if head[0] in ("C", "K") and len(head) == 2:  # C[1][x - t]: an arbitrary function
                return ["call", f"F{head[1]}", *map(r, a)]
            return ["opaque", "applied", *map(r, a)]
        if head in self.names.back:
            return ["call", self.names.back[head], *map(r, a)]
        if head in READ:
            return READ[head](r, a)
        if head == "SurveySymbol":
            return a[0]
        if head == "Rational":
            return ["divide", a[0], a[1]]
        if head == "Real":
            return self.real(a[0])
        if head == "Complex":
            return ["add", r(a[0]), ["multiply", r(a[1]), ["const", "i"]]]
        if head == "DirectedInfinity":
            return ["const", "zoo"] if not a else ["const", "oo"] if a[0] == 1 else ["negate", ["const", "oo"]] if a[0] == -1 else ["opaque", "DirectedInfinity", r(a[0])]
        if head in ("C", "K") and len(a) == 1 and isinstance(a[0], int):
            return self.constant(head, a[0])
        if head == "Power":
            return ["exp", r(a[1])] if a[0] == "E" else ["sqrt", r(a[0])] if a[1] == ["Rational", 1, 2] else ["power", r(a[0]), r(a[1])]
        if head == "List":
            lists = lambda e: isinstance(e, list) and e[0] == "List"
            if a and all(map(lists, a)) and not any(lists(y) for x in a for y in x[1:]):
                return ["matrix", *map(r, a)]
            plain = lambda e: ["list", *map(plain, e[1:])] if lists(e) else r(e)  # three levels of lists are no matrix, and hold none
            return ["list", *map(plain, a)]
        if head == "Piecewise":
            pairs = [["list", r(p[1]), r(p[2])] for p in a[0][1:]]
            default = a[1] if len(a) > 1 else 0
            return ["piecewise", *pairs, *([] if default in ("Undefined", "Indeterminate") else [["list", r(default), ["const", "true"]]])]
        if head == "ConditionalExpression":
            return ["opaque", "guard", r(a[0]), r(a[1])]
        if head == "Unequal":
            pairs = [["ne", r(x), r(y)] for k, x in enumerate(a) for y in a[k + 1:]]
            return pairs[0] if len(pairs) == 1 else ["and", *pairs]
        if head in RELATIONS:
            pairs = [[BACK[head], r(x), r(y)] for x, y in zip(a, a[1:])]
            return pairs[0] if len(pairs) == 1 else ["and", *pairs]
        if head == "Inequality":
            pairs = [[BACK[a[k + 1]], r(a[k]), r(a[k + 2])] for k in range(0, len(a) - 2, 2)]
            return pairs[0] if len(pairs) == 1 else ["and", *pairs]
        if head in ("Element", "NotElement"):
            members = a[0][1:] if isinstance(a[0], list) and a[0][0] == "Alternatives" else [a[0]]
            test = {"Reals": lambda x: ["eq", ["im", x], 0], "Integers": lambda x: ["eq", x, ["floor", ["re", x]]], "Complexes": lambda x: ["const", "true"]}.get(a[1] if isinstance(a[1], str) else "")
            if test is None:
                return ["opaque", head, *map(r, members)]
            parts = [test(r(x)) for x in members]
            inside = parts[0] if len(parts) == 1 else ["and", *parts]
            return inside if head == "Element" else ["not", inside]
        if head == "Gamma":
            return ["gamma", r(a[0])] if len(a) == 1 else ["gamma_upper", r(a[0]), r(a[1])] if len(a) == 2 else ["subtract", ["gamma_upper", r(a[0]), r(a[1])], ["gamma_upper", r(a[0]), r(a[2])]]
        if head == "PolyGamma" and len(a) == 2:
            return ["polygamma", r(a[0]), r(a[1])]
        if head == "PolyGamma":
            return ["digamma", r(a[0])]
        if head == "ProductLog":
            return ["lambert_w", *([0] if len(a) == 1 else []), *map(r, a)]
        if head in RECIPROCAL and len(a) == 1:
            return [RECIPROCAL[head], ["divide", 1, r(a[0])]]
        if head == "JacobiAmplitude" and len(a) == 2:
            return ["jacobi_am", r(a[0]), r(a[1])]
        if head == "Log" and len(a) == 2:
            return ["divide", ["log", r(a[1])], ["log", r(a[0])]]
        if head == "ArcTan" and len(a) == 2:
            return ["arg", ["add", r(a[0]), ["multiply", ["const", "i"], r(a[1])]]]
        if head in ONE_ARGUMENT and len(a) != 1:
            return ["opaque", head, *map(r, a)]
        if head == "EllipticE" and len(a) == 2:
            return ["elliptic_e_incomplete", r(a[0]), r(a[1])]
        if head == "Hypergeometric2F1":
            return ["hyper", ["list", r(a[0]), r(a[1])], ["list", r(a[2])], r(a[3])]
        if head == "Hypergeometric1F1":
            return ["hyper", ["list", r(a[0])], ["list", r(a[1])], r(a[2])]
        if head == "Hypergeometric0F1":
            return ["hyper", ["list"], ["list", r(a[0])], r(a[1])]
        if head == "HypergeometricPFQ":
            return ["hyper", ["list", *map(r, a[0][1:])], ["list", *map(r, a[1][1:])], r(a[2])]
        if head.startswith("Hypergeometric") and head.endswith("Regularized"):  # divided by the gamma functions of the lower parameters
            plain = r([head.removesuffix("Regularized"), *a])
            return plain if plain[0] == "opaque" else ["divide", plain, ["multiply", 1, *(["gamma", b] for b in plain[2][1:])]]
        if head == "ExpIntegralE":
            return ["multiply", ["power", r(a[1]), ["subtract", r(a[0]), 1]], ["gamma_upper", ["subtract", 1, r(a[0])], r(a[1])]]
        if head == "CubeRoot" or head == "Surd" and a[1] == 3:
            return ["real_cbrt", r(a[0])]
        if head == "UnitStep" and len(a) == 1:
            return ["piecewise", ["list", 1, ["ge", r(a[0]), 0]], ["list", 0, ["const", "true"]]]
        if head == "Integrate" and len(a) == 2:
            return ["integral", r(a[0]), *(map(r, a[1][1:]) if isinstance(a[1], list) and a[1][0] == "List" else [r(a[1])])]
        if head in ("Sum", "Product") and len(a) == 2 and len(a[1]) == 4:
            return [head.lower(), r(a[0]), *map(r, a[1][1:])]
        if head == "Limit" and len(a) >= 2 and isinstance(a[1], list) and a[1][0] == "Rule":
            return ["limit", r(a[0]), r(a[1][1]), r(a[1][2])]
        if head == "Root" and isinstance(a[0], list) and a[0][0] == "Function" and len(a[0]) == 2 and isinstance(a[1], int):
            return ["root_of", r(slot(a[0][1], "root_variable")), "root_variable", a[1] - 1]
        if head in BACK:
            return [BACK[head], *map(r, a)]
        return ["opaque", head, *map(r, a)]

    def real(self, text):
        """1.25`45.*^-7 -> a decimal"""
        m = re.fullmatch(r"(-?)(\d*\.?\d*)(?:``?[\d.]*)?(?:\*\^(-?\d+))?", text)
        if not m or not m[2].strip("."):
            return ["opaque", "Real"]
        digits = ("0" if m[2].startswith(".") else "") + m[2] + ("0" if m[2].endswith(".") else "")
        number = ["decimal", digits + (f"e{m[3]}" if m[3] else "")]
        return ["negate", number] if m[1] else number


def slot(e, name):
    if isinstance(e, list):
        return ["SurveySymbol", name] if e == ["Slot", 1] else [slot(x, name) for x in e]
    return e

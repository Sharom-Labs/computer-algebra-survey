"""The survey's expression trees to FriCAS's language, and back from its InputForm. Needs no FriCAS, so it can be tested alone."""
import re
from fractions import Fraction

from area_files import NotOffered
from expressions import walk

MANUAL = "https://fricas.github.io/api/"
CONSTANTS = {"pi": "%pi", "e": "%e", "i": "%i", "oo": "%plusInfinity", "zoo": "%infinity", "euler_gamma": "%gamma", "true": "true", "false": "false"}
HEADS = {  # functions with the same arguments
    **{f: f for f in "sin cos tan sec csc cot sinh cosh tanh sech csch coth sqrt exp log abs floor ceiling conjugate sign erf erfi binomial factorial li Ei Si Ci Shi Chi digamma polygamma polylog".split()},
    "gamma": "Gamma", "gamma_upper": "Gamma", "zeta": "riemannZeta", "re": "real", "im": "imag", "arg": "argument", "arcsin": "asin", "arccos": "acos", "arctan": "atan", "arsinh": "asinh", "arcosh": "acosh", "artanh": "atanh",
    "bessel_j": "besselJ", "bessel_y": "besselY", "bessel_i": "besselI", "bessel_k": "besselK", "airy_ai": "airyAi", "airy_bi": "airyBi", "elliptic_k": "ellipticK", "elliptic_e": "ellipticE",
    "hyper": "hypergeometricF", "heaviside": "unitStep", "beta": "Beta", "legendre_p": "legendreP", "hermite_h": "hermiteH", "chebyshev_t": "chebyshevT", "chebyshev_u": "chebyshevU",
}
BACK = {v: k for k, v in HEADS.items() if k != "gamma_upper"}
ABSENT = {"piecewise": "functions by cases", "min": "the minimum of symbolic expressions", "max": "the maximum of symbolic expressions", "and": "formulas of logic", "or": "formulas of logic", "not": "formulas of logic"}
WRITE, READ = {}, {}  # filled by the areas: {head: function(w, arguments)} and {FriCAS's name: function(r, arguments)}
RESERVED = set("by if then else elseif for in is isnt add with where while until repeat return break iterate free local has case not and or rem quo exquo div mod pretend rule suchthat rep do from import inline to xor true false print output".split())


class Names:
    """A name of the problem stays as it is, unless it means something in the language."""

    def __init__(self, symbols, functions):
        self.there, self.functions = {}, set(functions)
        self.option = ""  # for the integrals between bounds that stand inside of other expressions
        for name in [*symbols, *functions]:
            new = re.sub(r"[\W_]", "", name) or "x"  # _ is a sign of its own in FriCAS
            new = new if new[0].isalpha() and new.lower() not in RESERVED and not new.startswith("zz") else f"zx{new}"
            while new in self.there.values():
                new += "1"
            self.there[name] = new
        self.back = {v: k for k, v in self.there.items()}

    def constant(self, name):
        """%BK0 -> BK0, unless the problem has that name already"""
        name = re.sub(r"\W", "", name) or "C"
        while name in self.there:
            name += "_"
        return name


LOOSE, SUM, TERM, POWER, ATOM = range(5)  # how strongly a text holds together


def write(e, names, least=LOOSE):
    """Tree -> input text, in brackets if it holds together less than `least`."""
    text, strength = written(e, names)
    return text if strength >= least else f"({text})"


def written(e, names):
    """(text, how strongly it holds together)"""
    w = lambda x, least=LOOSE: write(x, names, least)
    if isinstance(e, int):
        return str(e), ATOM if e >= 0 else SUM
    if isinstance(e, str):
        return names.there[e], ATOM
    head, *a = e
    if head == "const":
        return CONSTANTS[a[0]], ATOM
    if head == "decimal":
        f = Fraction(a[0])
        return f"{f.numerator}/{f.denominator}", TERM if f >= 0 else SUM
    if head == "ref":
        return f"zzresult{a[0]}", ATOM
    if head in WRITE:
        return WRITE[head](w, a), ATOM
    if head in ABSENT:
        raise NotOffered(ABSENT[head], f"{MANUAL}Expression.html")
    if head == "call":
        return f"{names.there[a[0]]}({', '.join(map(w, a[1:]))})", ATOM
    if head == "list":
        return f"[{', '.join(map(w, a))}]", ATOM
    if head == "matrix":
        return f"matrix([{', '.join(map(w, a))}])", ATOM
    if head == "derivative":
        body = w(a[0]) if isinstance(a[0], list) and a[0][0] == "call" else f"{w(a[0], ATOM)}::EXPR(INT)"  # D doesn't take a number
        return f"D({body}, {w(a[1])}{f', {w(a[2])}' if a[2] != 1 else ''})", ATOM
    if head == "integral":
        call = f"integrate({w(a[0])}, {w(a[1])})" if len(a) == 2 else f"integrate({w(a[0])}, {w(a[1])} = {segment(w, a[2], a[3])}{names.option})"
        return f"{call}::EXPR(INT)", POWER  # an expression, and not one of several answers
    if head in ("sum", "product"):
        if "oo" in str(a[2:]):
            raise NotOffered(f"infinite {head}s", f"{MANUAL}FunctionSpaceSum.html")
        return f"{head}({w(a[0])}, {w(a[1])} = {segment(w, a[2], a[3])})", ATOM
    if head == "at":
        return f"eval({w(a[0])}, {w(a[1])} = {w(a[2])})", ATOM
    if head == "eq":
        return f"{w(a[0], SUM)} = {w(a[1], SUM)}", LOOSE
    if head in ("ne", "lt", "le", "gt", "ge"):
        raise NotOffered("inequalities between symbolic expressions", f"{MANUAL}Expression.html")
    if head == "negate":
        return ("%minusInfinity", ATOM) if a[0] == ["const", "oo"] else (f"-{w(a[0], TERM)}", SUM)
    if head == "add":
        return " + ".join([w(a[0], SUM), *(w(x, TERM) for x in a[1:])]), SUM
    if head == "subtract":
        return f"{w(a[0], SUM)} - {w(a[1], TERM)}", SUM
    if head == "multiply":
        return "*".join([w(a[0], TERM), *(w(x, POWER) for x in a[1:])]), TERM
    if head == "divide":
        return f"{w(a[0], TERM)}/{w(a[1], POWER)}", TERM
    if head == "power":
        return f"{w(a[0], ATOM)}^{w(a[1], ATOM)}", POWER
    if head == "lambert_w" and a[0] == 0:
        return f"lambertW({w(a[1])})", ATOM
    if head == "arccot":  # FriCAS's own acot lies between 0 and %pi
        return f"atan(1/{w(a[0], ATOM)})", ATOM
    if head in ("sign", "arg") and any(isinstance(x, str) and x in names.there for x in walk(a[0])):
        raise NotOffered({"sign": "the sign", "arg": "the argument"}[head] + " of a symbolic expression", f"{MANUAL}Expression.html")
    if head == "real_cbrt":
        raise NotOffered("the real cube root", f"{MANUAL}Expression.html")
    if head == "lambert_w":
        raise NotOffered("other branches of the Lambert W function", f"{MANUAL}Expression.html")
    if head == "elliptic_e_incomplete":
        raise NotOffered("elliptic integrals by their angle", f"{MANUAL}Expression.html")
    if head == "legendre_p" and not isinstance(a[0], int):
        return f"legendreP({w(a[0])}, 0, {w(a[1])})", ATOM
    if head == "laguerre_l":  # (n, x), or (n, x, a)
        return f"laguerreL({w(a[0])}, {w(a[2]) if len(a) == 3 else 0}, {w(a[1])})", ATOM
    if head == "erfc":
        return f"(1 - erf({w(a[0])}))", ATOM
    if head == "beta" and len(a) == 2 or head in HEADS:
        return f"{HEADS[head]}({', '.join(map(w, a))})", ATOM
    raise NotImplementedError(f"no function {head}")


def segment(w, low, high):
    return f"{w(low, ATOM)}..{w(high, ATOM)}"


def parse(text):
    """The printed InputForm -> nested lists; "..." becomes ["String", text]. FriCAS prints -1 as "- 1"."""
    tokens = re.findall(r'"(?:[^"\\]|\\.)*"|[()]|[^\s()"]+', text)
    stack = [[]]
    k = 0
    while k < len(tokens):
        t = tokens[k]
        if t == "(":
            stack.append([])
        elif t == ")":
            done = stack.pop()
            stack[-1].append(done)
        elif t == "-" and k + 1 < len(tokens) and re.fullmatch(r"\d[\d.]*(e-?\d+)?", tokens[k + 1]) and (stack[-1] or len(stack) == 1):
            stack[-1].append(number("-" + tokens[k + 1]))
            k += 1
        else:
            stack[-1].append(["String", t[1:-1]] if t[0] == '"' else number(t) if re.fullmatch(r"-?\d[\d.]*(e-?\d+)?", t) else t)
        k += 1
    if len(stack) != 1 or len(stack[0]) != 1:
        raise ValueError(f"Unreadable: {text[:200]}")
    return stack[0][0]


def linear(e, least=LOOSE):
    """A nested list as one line of input, for the reader of the page"""
    if isinstance(e, int):
        return str(e) if e >= 0 or least < TERM else f"({e})"
    if isinstance(e, str):
        return e
    if not e:
        return "()"
    head, *a = e
    if not isinstance(head, str):
        return f"{linear(a[0])}" if len(a) == 1 else "(" + ", ".join(map(linear, a)) + ")"
    if head == "Real":
        return a[0]
    if head == "String":
        return f'"{a[0]}"'
    if head == "::":
        return linear(a[0], least)
    if head == "construct":
        return "[" + ", ".join(map(linear, a)) + "]"
    if head == "equation":
        return " = ".join(linear(x, SUM) for x in a)
    if head == "SEGMENT":
        return "..".join(linear(x, ATOM) for x in a)
    if head in ("plusInfinity", "minusInfinity", "infinity", "pi") and not a:
        return "%" + head
    if head == "primeFactor":
        return f"{linear(a[0], ATOM)}^{a[1]}" if a[1] != 1 else linear(a[0], POWER)
    if head == "complex" and len(a) == 2:
        return linear(a[0], least) if a[1] == 0 else f"({linear(a[0])} + {linear(a[1], ATOM)}*%i)" if a[0] != 0 else "%i" if a[1] == 1 else f"{linear(a[1], ATOM)}*%i"
    if head in ("*", "/") and len(a) == 2 and a[head == "/"] in (1, ["complex", 1, 0]):  # 1*x, and x/1
        return linear(a[head == "*"], least)
    if head == "exp" and len(a) == 1:
        text, strength = "%e^" + linear(a[0], ATOM), POWER
    elif head == "+" and len(a) == 2:
        right = linear(a[1], SUM)
        text, strength = f"{linear(a[0], SUM)} - {right[1:]}" if right[0] == "-" else f"{linear(a[0], SUM)} + {right}", SUM
    elif head == "*" and len(a) == 2:
        text = "-" + linear(a[1], TERM) if a[0] == -1 else f"{a[0]}*{linear(a[1], POWER)}" if isinstance(a[0], int) else f"{linear(a[0], TERM)}*{linear(a[1], POWER)}"
        strength = SUM if text[0] == "-" else TERM
    elif head == "-":
        text, strength = f"-{linear(a[0], TERM)}" if len(a) == 1 else f"{linear(a[0], SUM)} - {linear(a[1], TERM)}", SUM
    elif head == "/" and len(a) == 2:
        text, strength = f"{linear(a[0], TERM)}/{linear(a[1], ATOM)}", TERM
    elif head == "^" and len(a) == 2:
        text, strength = f"sqrt({linear(a[0])})" if a[1] == ["/", 1, 2] else f"{linear(a[0], ATOM)}^{linear(a[1], ATOM)}", POWER
    else:
        text, strength = f"{head}({', '.join(map(linear, a))})", ATOM
    return text if strength >= least else f"({text})"


def number(t):
    return int(t) if re.fullmatch(r"-?\d+", t) else ["Real", t]


class Reader:
    """FriCAS's InputForm, as nested lists, -> tree. What isn't known becomes `opaque`, never a guess."""

    def __init__(self, names):
        self.names, self.new = names, set()

    def name(self, t):
        if t in self.names.back:
            return self.names.back[t]
        if t in ("true", "false"):
            return ["const", t]
        if t == "%gamma":
            return ["const", "euler_gamma"]
        if re.fullmatch(r"%+[A-Za-z]+\d*|zz[a-z]+\d+", t):
            new = self.names.constant(t.removeprefix("zz").upper() if t.startswith("zz") else t)
            self.new.add(new)
            return new
        return ["opaque", t]

    def read(self, e):
        r = self.read
        if isinstance(e, int):
            return e
        if isinstance(e, str):
            return self.name(e)
        if not e:
            return ["opaque", "empty"]
        head, *a = e
        if not isinstance(head, str):
            if head[:1] == ["$elt"] and head[-1] == "index":  # a number in a finite field
                return r(a[0])
            return ["opaque", "applied", *map(r, a)]
        if head == "Real":
            return ["negate", ["decimal", a[0][1:]]] if a[0][0] == "-" else ["decimal", a[0]]
        if head == "String":
            return ["opaque", a[0][:60]]
        if head in self.names.back and self.names.back[head] in self.names.functions:
            return ["call", self.names.back[head], *map(r, a)]
        if head in READ:
            return READ[head](r, a)
        if head == "::":
            return r(a[0])
        if head == "construct":
            return ["list", *map(r, a)]
        if head == "vector":
            return r(a[0])
        if head == "matrix":
            return ["matrix", *(r(x) for x in a[0][1:])]
        if head in ("equation", "="):
            return ["eq", *map(r, a)]
        if head == "+":
            return ["add", *map(r, a)]
        if head == "*":
            return r(a[1]) if a[0] in (1, ["complex", 1, 0]) and len(a) == 2 else ["multiply", *map(r, a)]
        if head == "-":
            return ["negate", r(a[0])] if len(a) == 1 else ["subtract", *map(r, a)]
        if head == "/":
            return r(a[0]) if a[1] in (1, ["complex", 1, 0]) else ["divide", *map(r, a)]
        if head == "^":
            return ["sqrt", r(a[0])] if a[1] == ["/", 1, 2] else ["power", *map(r, a)]
        if head == "nthRoot":
            return ["power", r(a[0]), ["divide", 1, r(a[1])]]
        if head == "pi" and not a:
            return ["const", "pi"]
        if head == "%gamma" and not a:
            return ["const", "euler_gamma"]
        if head in ("plusInfinity", "minusInfinity", "infinity") and not a:
            return {"plusInfinity": ["const", "oo"], "minusInfinity": ["negate", ["const", "oo"]], "infinity": ["const", "zoo"]}[head]
        if head == "complex":
            return r(a[0]) if a[1] == 0 else ["add", r(a[0]), ["multiply", r(a[1]), ["const", "i"]]]
        if head == "float":  # a mantissa, an exponent, and a base
            return ["multiply", a[0], ["power", a[2], a[1]]]
        if head == "primeFactor":
            return ["power", r(a[0]), a[1]]
        if head == "D":  # of an unknown function
            f, orders = e, {}
            while f[0] == "D":
                x = r(f[2])
                orders[x] = orders.get(x, 0) + 1
                f = f[1]
            f = r(f)
            if f[0] == "call" and all(isinstance(x, str) for x in f[2:]):
                return ["partial", f[1], ["list", *(orders.get(x, 0) for x in f[2:])], *f[2:]]
            for x, n in orders.items():
                f = ["derivative", f, x, n]
            return f
        if head == "eval":
            f, x, value = r(a[0]), r(a[1]), r(a[2])
            return [*f[:3], *(value if y == x else y for y in f[3:])] if f[0] == "partial" else ["at", f, x, value]
        if head == "integral":
            if len(a) == 2 and isinstance(a[1], list) and a[1][0] == "equation":
                return ["integral", r(a[0]), r(a[1][1]), *map(r, a[1][2][1:])]
            return ["integral", *map(r, a)]
        if head in ("sum", "product", "summation"):
            if len(a) == 2 and isinstance(a[1], list) and a[1][0] == "equation":
                return ["product" if head == "product" else "sum", r(a[0]), r(a[1][1]), *map(r, a[1][2][1:])]
            return ["opaque", "indefinite sum", *map(r, a)]
        if head == "rootOf":  # any of the roots, but the same one everywhere
            return ["root_of", r(a[0]), r(a[1]), 0]
        if head == "dilog":  # of 1 - x
            return ["polylog", 2, ["subtract", 1, r(a[0])]]
        if head == "lambertW":
            return ["lambert_w", 0, r(a[0])]
        if head == "Gamma":
            return ["gamma" if len(a) == 1 else "gamma_upper", *map(r, a)]
        if head == "ellipticF":  # of the sine of the angle
            return ["elliptic_f", ["arcsin", r(a[0])], r(a[1])]
        if head == "ellipticE" and len(a) == 2:
            return ["elliptic_e_incomplete", ["arcsin", r(a[0])], r(a[1])]
        if head == "acot":
            return ["subtract", ["divide", ["const", "pi"], 2], ["arctan", r(a[0])]]
        if head == "fresnelS":
            return ["fresnel_s", r(a[0])]
        if head == "fresnelC":
            return ["fresnel_c", r(a[0])]
        if head == "legendreP" and len(a) == 3 and a[1] == 0:
            return ["legendre_p", r(a[0]), r(a[2])]
        if head == "laguerreL" and len(a) == 3:
            return ["laguerre_l", r(a[0]), r(a[2]), *([r(a[1])] if a[1] != 0 else [])]
        if head in ("airyAiPrime", "airyBiPrime"):
            return [f"airy_{head[4:6].lower()}_prime", r(a[0])]
        if head in BACK:
            return [BACK[head], *map(r, a)]
        return ["opaque", head, *map(r, a)]

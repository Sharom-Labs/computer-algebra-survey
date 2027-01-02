"""The survey's expression trees to Maxima's language and back. Needs no Maxima, so it can be tested alone."""
import re
from fractions import Fraction

CONSTANTS = {"pi": "%pi", "e": "%e", "i": "%i", "oo": "inf", "zoo": "infinity", "euler_gamma": "%gamma", "true": "true", "false": "false"}
HEADS = {  # functions with the same arguments
    **{f: f for f in "sin cos tan sec csc cot sinh cosh tanh sech csch coth sqrt exp log abs floor ceiling conjugate gamma log_gamma erf erfc erfi zeta binomial min max bessel_j bessel_y bessel_i bessel_k fresnel_s fresnel_c airy_ai airy_bi".split()},
    "sign": "signum", "re": "realpart", "im": "imagpart", "arg": "carg", "arcsin": "asin", "arccos": "acos", "arctan": "atan", "arccot": "acot", "arsinh": "asinh", "arcosh": "acosh", "artanh": "atanh",
    "Ei": "expintegral_ei", "Si": "expintegral_si", "Ci": "expintegral_ci", "Shi": "expintegral_shi", "Chi": "expintegral_chi", "li": "expintegral_li", "gamma_upper": "gamma_incomplete", "gamma_lower": "gamma_incomplete_lower",
    "elliptic_k": "elliptic_kc", "elliptic_e": "elliptic_ec", "elliptic_f": "elliptic_f", "elliptic_e_incomplete": "elliptic_e", "hyper": "hypergeometric", "factorial": "factorial",
}
RELATIONS = {"eq": "=", "ne": "#", "lt": "<", "le": "<=", "gt": ">", "ge": ">="}
# What Maxima calls things inside; verbs begin with $ and nouns with %, which makes no difference for us.
BACK = {**{v: k for k, v in HEADS.items()}, "mplus": "add", "mtimes": "multiply", "rat": "divide", "mabs": "abs", "mfactorial": "factorial", "mequal": "eq", "mnotequal": "ne", "mlessp": "lt", "mleqp": "le",
        "mgreaterp": "gt", "mgeqp": "ge", "equal": "eq", "notequal": "ne", "mand": "and", "mor": "or", "mnot": "not", "integrate": "integral", "sum": "sum", "product": "product", "limit": "limit"}
NAMES = {"$%pi": "pi", "$%e": "e", "$%i": "i", "$inf": "oo", "$infinity": "zoo", "$%gamma": "euler_gamma", "true": "true", "false": "false"}
WRITE, READ = {}, {}  # filled by the areas: {head: function(w, arguments)} and {Maxima's name: function(r, arguments)}
RESERVED = set("""and or not if then else elseif do for from thru step next while unless in go return lambda block true false inf minf infinity und ind zeroa zerob all done
 gamma beta zeta psi delta li sum product limit diff integrate solve sin cos tan exp log abs max min mod gcd lcm fib euler bern rank row col minor trace vector scalar ev at del ident diag domain modulus order
 first second third rest last length part op args lhs rhs num denom content divide factor expand ratio sign signum context facts error time values functions arrays rules labels matrix""".split())


class Names:
    """A name of the problem stays as it is, unless it means something in the language."""

    def __init__(self, symbols, functions):
        self.there, self.functions = {}, set(functions)
        for name in [*symbols, *functions]:
            new = re.sub(r"\W", "", name) or "x"
            new = new if new[0].isalpha() and new.lower() not in RESERVED else f"{new}_1" if new[0].isalpha() else f"x{new}"
            while new in self.there.values():
                new += "1"
            self.there[name] = new
        self.back = {v: k for k, v in self.there.items()}

    def constant(self, name):
        """A new constant such as %c, %k1, %r2, or %z17 -> C, K1, R2, Z17, unless the problem has that name already"""
        name = name.lstrip("%").upper()
        while name in self.there:
            name += "_"
        return name


def inside(name):
    """Lisp writes small letters as capitals, and capitals as small ones, unless a name has both."""
    return name.swapcase() if name.isupper() or name.islower() else name


LOOSE, SUM, TERM, POWER, ATOM = range(5)  # how strongly a text holds together


def write(e, names, equal="=", exact=True, least=LOOSE):
    """Tree -> input text, in brackets if it holds together less than `least`. `equal`: "=" makes an equation, "equal" a claim."""
    text, strength = written(e, names, equal, exact)
    return text if strength >= least else f"({text})"


def written(e, names, equal, exact):
    """(text, how strongly it holds together)"""
    w = lambda x, least=LOOSE: write(x, names, equal, exact, least)
    if isinstance(e, int):
        return str(e), ATOM if e >= 0 else SUM
    if isinstance(e, str):
        return names.there[e], ATOM
    head, *a = e
    if head == "const":
        return CONSTANTS[a[0]], ATOM
    if head == "decimal":
        if not exact:
            return repr(float(a[0])), ATOM if a[0][0] != "-" else SUM
        f = Fraction(a[0])
        return f"{f.numerator}/{f.denominator}", TERM if f >= 0 else SUM
    if head == "ref":
        return f"result_{a[0]}", ATOM
    if head in WRITE:
        return WRITE[head](w, a), ATOM
    if head == "call":
        return f"{names.there[a[0]]}({', '.join(map(w, a[1:]))})", ATOM
    if head == "list":
        return f"[{', '.join(map(w, a))}]", ATOM
    if head == "matrix":
        return f"matrix({', '.join(map(w, a))})", ATOM
    if head == "piecewise":
        last = a[-1][2] == ["const", "true"]
        text = w(a[-1][1]) if last else "und"
        for p in reversed(a[:-1] if last else a):
            text = f"if {write(p[2], names, 'equal', exact)} then {w(p[1])} else {text}"
        return text, LOOSE
    if head == "derivative":
        return f"diff({w(a[0])}, {w(a[1])}{f', {w(a[2])}' if a[2] != 1 else ''})", ATOM
    if head == "integral":
        return f"integrate({', '.join(map(w, a))})", ATOM
    if head in ("sum", "product"):
        return f"{head}({', '.join(map(w, a))})", ATOM
    if head == "at":
        return f"at({w(a[0])}, {w(a[1])} = {w(a[2])})", ATOM
    if head in RELATIONS:
        if equal == "equal" and head in ("eq", "ne"):
            return f"{'equal' if head == 'eq' else 'notequal'}({w(a[0])}, {w(a[1])})", ATOM
        return f"{w(a[0], SUM)} {RELATIONS[head]} {w(a[1], SUM)}", LOOSE
    if head in ("and", "or"):
        return f" {head} ".join(w(x, SUM) for x in a), LOOSE
    if head == "not":
        return f"not {w(a[0], SUM)}", LOOSE
    if head == "negate":
        return ("minf", ATOM) if a[0] == ["const", "oo"] else (f"-{w(a[0], TERM)}", SUM)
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
    if head == "real_cbrt":
        return f"signum({w(a[0])})*abs({w(a[0])})^(1/3)", TERM
    if head == "heaviside" and len(a) == 1:  # hstep is 1/2 at 0
        return f"hstep({w(a[0])})", ATOM
    if head == "lambert_w":
        return f"lambert_w({w(a[1])})" if a[0] == 0 else f"generalized_lambert_w({w(a[0])}, {w(a[1])})", ATOM
    if head in ("digamma", "polygamma"):
        return f"psi[{w(a[0]) if head == 'polygamma' else 0}]({w(a[-1])})", ATOM
    if head == "polylog":
        return f"li[{w(a[0])}]({w(a[1])})", ATOM
    if head not in HEADS:
        raise NotImplementedError(f"no function {head}")
    return f"{HEADS[head]}({', '.join(map(w, a))})", ATOM


class Reader:
    """Maxima's internal form, as nested lists [head, argument, ...], -> tree. What isn't known becomes `opaque`, never a guess."""

    def __init__(self, names):
        self.names, self.new = names, set()  # new: constants that Maxima brings in

    def constant(self, name):
        new = self.names.constant(name)
        self.new.add(new)
        return new

    def name(self, text):
        """An atom"""
        if text.lower() in NAMES:
            return ["const", NAMES[text.lower()]]
        if text.lower() == "$minf":
            return ["negate", ["const", "oo"]]
        if text.lower() in ("$und", "$ind"):
            return ["opaque", "undefined"]
        plain = inside(text.removeprefix("$"))
        if plain in self.names.back:
            return self.names.back[plain]
        if re.fullmatch(r"%[a-z]+_?\d*", plain):
            return self.constant(plain)
        if re.fullmatch(r"i\d+", plain):  # the index of a sum that Maxima writes
            return plain
        return ["opaque", plain]

    def read(self, e):
        r = self.read
        if isinstance(e, int):
            return e
        if isinstance(e, str):
            return self.name(e)
        head, *a = e
        if isinstance(head, list):
            return ["opaque", "applied", r(head), *map(r, a)]
        if head == "Real":
            text = a[0].lower().replace("b", "e").replace("d", "e")
            return ["negate", ["decimal", text[1:]]] if text[0] == "-" else ["decimal", text]
        if head == "String":
            return ["opaque", "text"]
        if head == "Subscript":
            plain = inside(a[0].removeprefix("$"))
            if re.fullmatch(r"%[a-z]+", plain) and isinstance(a[1], int):  # %k[1]
                return self.constant(f"{plain}{a[1]}")
            return ["call", self.names.back[plain], *map(r, a[1:])] if plain in self.names.back else ["opaque", "subscript", *map(r, a[1:])]
        plain = inside(head.lstrip("$%"))
        if plain in self.names.functions or self.names.back.get(plain) in self.names.functions:
            return ["call", self.names.back[plain], *map(r, a)]
        if plain in READ:
            return READ[plain](r, a)
        if head == "MQAPPLY" and isinstance(a[0], list) and a[0][0] == "Subscript":
            index, which = r(a[0][2]), a[0][1].lower()
            if which == "$li":
                return ["polylog", index, r(a[1])]
            if which == "$psi":
                return ["digamma", r(a[1])] if index == 0 else ["polygamma", index, r(a[1])]
            return ["opaque", "applied", *map(r, a[1:])]
        if plain == "mexpt":
            return ["exp", r(a[1])] if a[0] == "$%E" else ["sqrt", r(a[0])] if isinstance(a[1], list) and a[1] == ["RAT", 1, 2] else ["power", r(a[0]), r(a[1])]
        if plain == "mlist":
            return ["list", *map(r, a)]
        if plain == "matrix":
            return ["matrix", *map(r, a)]
        if plain == "mcond":
            pairs = [["list", r(a[k + 1]), ["const", "true"] if a[k] == "true" else r(a[k])] for k in range(0, len(a) - 1, 2)]
            return ["piecewise", *(p for p in pairs if p[1] != ["opaque", "undefined"])]
        if plain == "derivative":
            f = r(a[0])
            if len(a) > 3 and isinstance(f, list) and f[0] == "call" and all(isinstance(x, str) for x in f[2:]):
                orders = {r(a[k]): a[k + 1] for k in range(1, len(a), 2)}
                return ["partial", f[1], ["list", *(orders.get(x, 0) for x in f[2:])], *f[2:]]
            for k in range(1, len(a), 2):
                f = ["derivative", f, r(a[k]), r(a[k + 1]) if isinstance(a[k + 1], list) or isinstance(a[k + 1], str) else a[k + 1]]
            return f
        if plain == "at":
            f = r(a[0])
            for c in a[1][1:] if a[1][0] == "MLIST" else [a[1]]:
                f = ["at", f, r(c[1]), r(c[2])]
            return f
        if plain == "atan2":
            return ["arg", ["add", r(a[1]), ["multiply", ["const", "i"], r(a[0])]]]
        if plain == "lambert_w":
            return ["lambert_w", 0, r(a[0])]
        if plain == "generalized_lambert_w":
            return ["lambert_w", *map(r, a)]
        if plain == "hstep":
            return ["heaviside", r(a[0])]
        if plain == "unit_step":
            return ["piecewise", ["list", 0, ["le", r(a[0]), 0]], ["list", 1, ["const", "true"]]]
        if plain == "limit":
            return ["opaque", "limit", *map(r, a)]
        if plain == "round":
            return ["floor", ["add", r(a[0]), ["divide", 1, 2]]]
        if plain == "beta":
            return ["beta", *map(r, a)]
        if plain == "set":
            return ["opaque", "set", *map(r, a)]
        if plain in BACK:
            return [BACK[plain], *map(r, a)]
        return ["opaque", plain, *map(r, a)]

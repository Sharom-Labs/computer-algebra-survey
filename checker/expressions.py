"""The neutral expression tree and its text form.

Tree (JSON): an integer; a string, which is a symbol; or a list [head, argument, ...].
Nothing is evaluated or reordered: `1/2` is ["divide", 1, 2] and `x + 0` stays `x + 0`.

Text: `a + b - c`, `a*b/c`, `a^b` (right associative, above unary minus: -x^2 is -(x^2)),
`f(x)`, `[a, b]` (list), `=  != < <= > >=`, `and`, `or`, `not`, `@s1` (result of step s1).
The constants are `pi`, `e`, `i`, `oo`, `true`, `false`; they can't be symbol names.
`reader="verin"` also reads the Unicode one-line form that Verin prints.
"""
import re

CONSTANTS = ("pi", "e", "i", "oo", "true", "false", "zoo", "euler_gamma")
# head: (least, most) number of arguments; None is unlimited
HEADS = {
    "add": (2, None), "subtract": (2, 2), "negate": (1, 1), "multiply": (2, None), "divide": (2, 2),
    "power": (2, 2), "const": (1, 1), "decimal": (1, 1), "ref": (1, 1),
    "sqrt": (1, 1), "real_cbrt": (1, 1), "exp": (1, 1), "log": (1, 1),
    **{f: (1, 1) for f in "sin cos tan sec csc cot arcsin arccos arctan sinh cosh tanh sech csch coth "
       "arsinh arcosh artanh arccot abs sign re im conjugate arg floor ceiling factorial gamma log_gamma "
       "erf erfc erfi Ei Si Ci Shi Chi li zeta".split()},
    "heaviside": (1, 2),      # heaviside(x), or heaviside(x, value at 0); without it the value at 0 is 1/2
    "lambert_w": (2, 2),      # lambert_w(branch, argument)
    "digamma": (1, 1), "polygamma": (2, 2), "polylog": (2, 2), "gamma_upper": (2, 2), "gamma_lower": (2, 2),
    "bessel_j": (2, 2), "bessel_y": (2, 2), "bessel_i": (2, 2), "bessel_k": (2, 2),  # (order, argument)
    "binomial": (2, 2), "min": (1, None), "max": (1, None), "hyper": (3, 3),  # hyper([a1, ...], [b1, ...], z)
    "elliptic_k": (1, 1), "elliptic_e": (1, 1), "elliptic_f": (2, 2), "elliptic_e_incomplete": (2, 2), "jacobi_am": (2, 2),  # parameter m, not modulus k
    "fresnel_s": (1, 1), "fresnel_c": (1, 1),
    "call": (2, None),        # call(f, x): an unknown function; text y(t)
    "derivative": (3, 3),     # derivative(body, variable, order)
    "integral": (2, 4), "sum": (4, 4), "product": (4, 4), "limit": (3, 4), "at": (3, 3),
    "root_of": (3, 3),        # root_of(polynomial, variable, index): order of the index as the system says
    "piecewise": (1, None),   # piecewise([value, condition], ...)
    "list": (0, None), "matrix": (1, None),
    **{r: (2, 2) for r in ("eq", "ne", "lt", "le", "gt", "ge")},
    "and": (1, None), "or": (1, None), "not": (1, 1),
    "opaque": (1, None),      # something the reader doesn't know; never in a problem
}
RELATIONS = {"=": "eq", "!=": "ne", "<": "lt", "<=": "le", ">": "gt", ">=": "ge", "≠": "ne", "≤": "le", "≥": "ge"}
SUPER = dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-"))
SUBSCRIPT = dict(zip("₀₁₂₃₄₅₆₇₈₉", "0123456789"))
VERIN = {"real_part": "re", "imaginary_part": "im", "gamma_function": "gamma", "error_function": "erf",
         "complementary_error_function": "erfc", "imaginary_error_function": "erfi", "phase": "arg",
         "exponential_integral": "Ei", "sine_integral": "Si", "cosine_integral": "Ci",
         "logarithmic_integral": "li", "hyperbolic_sine_integral": "Shi", "hyperbolic_cosine_integral": "Chi",
         "zeta_function": "zeta", "fresnel_sine": "fresnel_s", "fresnel_cosine": "fresnel_c"}
TOKEN = re.compile(r"\s*(?:(\d+\.\d+…?|\d+)|(@\w+)|([A-Za-zα-ωΑ-Ω_][A-Za-z0-9_]*)|([⁰¹²³⁴⁵⁶⁷⁸⁹⁻]+)|([′″‴⁗]+)|((?:∂[₀-₉]+)+)"
                   r"|(!=|<=|>=|\*\*|[-+*/^()\[\],=<>|·≠≤≥√∛∜ⅈℯ∞π∧∨¬∈ℝℂℤℕℚ↦±]))")


class Unreadable(ValueError):
    pass


class Reader:
    def __init__(self, text, reader, functions):
        self.verin, self.functions, self.tokens, at = reader == "verin", functions, [], 0
        text = text.rstrip()
        while at < len(text):
            m = TOKEN.match(text, at)
            if not m:
                raise Unreadable(f"at {text[at:at + 20]!r}")
            kind = ("number", "ref", "name", "super", "prime", "partial", "op")[m.lastindex - 1]
            self.tokens.append((kind, m.group(m.lastindex), m.start(m.lastindex), m.end()))
            at = m.end()
        self.at = 0

    def peek(self, k=0):
        return self.tokens[self.at + k][:2] if self.at + k < len(self.tokens) else ("end", "")

    def take(self, value=None):
        token = self.peek()
        if value is not None and token[1] != value:
            raise Unreadable(f"expected {value!r}, found {token[1]!r}")
        self.at += 1
        return token[1]

    def tight(self):  # no space between the last token and this one
        return self.tokens[self.at][2] == self.tokens[self.at - 1][3]

    def all(self):
        value = self.disjunction()
        if self.peek()[0] != "end":
            raise Unreadable(f"left over: {self.peek()[1]!r}")
        return value

    def chain(self, words, head, below):
        parts = [below()]
        while self.peek()[1] in words:
            self.take()
            parts.append(below())
        return parts[0] if len(parts) == 1 else [head, *parts]

    def disjunction(self):
        return self.chain(("or", "∨"), "or", self.conjunction)

    def conjunction(self):
        return self.chain(("and", "∧"), "and", self.negation)

    def negation(self):
        if self.peek()[1] in ("not", "¬"):
            self.take()
            return ["not", self.negation()]
        return self.relation()

    def relation(self):
        parts, left = [], self.sum()
        while self.peek()[1] in RELATIONS or (self.verin and self.peek()[1] == "∈"):
            op = self.take()
            if op == "∈":
                right = ["opaque", "set", str(self.postfix())]
                parts.append(["opaque", "element_of", left, right])
            else:
                right = self.sum()
                parts.append([RELATIONS[op], left, right])
            left = right
        return left if not parts else parts[0] if len(parts) == 1 else ["and", *parts]

    def sum(self):
        value = self.product()
        while self.peek()[1] in ("+", "-"):
            if self.take() == "+":
                right = self.product()
                value = [*value, right] if value_is(value, "add") else ["add", value, right]
            else:
                value = ["subtract", value, self.product()]
        return value

    def product(self):
        value = self.unary()
        while self.peek()[1] in ("*", "/", "·"):
            if self.take() != "/":
                right = self.unary()
                value = [*value, right] if value_is(value, "multiply") else ["multiply", value, right]
            else:
                value = ["divide", value, self.unary()]
        return value

    def unary(self):
        if self.peek()[1] in ("-", "+"):
            sign = self.take()
            inner = self.unary()
            return inner if sign == "+" else -inner if isinstance(inner, int) and self.tokens[self.at - 1][0] == "number" else ["negate", inner]
        return self.power()

    def power(self):
        base = self.postfix()
        if self.peek()[0] == "super":
            exponent = int("".join(SUPER[c] for c in self.take()))
            base = self.guarded(["power", base, exponent])
        if self.peek()[1] in ("^", "**"):
            self.take()
            return ["power", base, self.unary()]
        return base

    def arguments(self, close=")"):
        out = []
        while self.peek()[1] != close:
            if out:
                self.take(",")
                if self.peek()[1] == close:
                    break
            out.append(self.disjunction())
        self.take(close)
        return out

    def postfix(self):
        return self.guarded(self.atom())

    def guarded(self, value):
        while self.verin and self.peek()[1] == "(" and self.at and not self.tight():  # a guard: `value  (condition)`
            self.take()
            conditions = self.arguments()
            value = ["opaque", "guard", value, conditions[0] if len(conditions) == 1 else ["and", *conditions]]
        return value

    def atom(self):
        kind, text = self.peek()
        if kind == "number":
            self.take()
            return int(text) if text.isdigit() else ["decimal", text.rstrip("…")]
        if kind == "ref":
            return ["ref", self.take()[1:]]
        if text in ("√", "∛", "∜"):
            self.take()
            inner = self.atom()
            return ["sqrt", inner] if text == "√" else ["power", inner, ["divide", 1, 3 if text == "∛" else 4]]
        if text in ("ⅈ", "ℯ", "∞", "π"):
            self.take()
            return ["const", {"ⅈ": "i", "ℯ": "e", "∞": "oo", "π": "pi"}[text]]
        if text in "ℝℂℤℕℚ" and text:
            return ["opaque", "set", self.take()]
        if text == "|":
            self.take()
            inner = self.sum()
            self.take("|")
            return ["abs", inner]
        if text == "[":
            self.take()
            return ["list", *self.arguments("]")]
        if text == "(":
            self.take()
            inner = self.arguments()
            # a function value in Verin's text: (t ↦ body)
            return inner[0] if len(inner) == 1 and self.tokens[self.at - 2][1] != "," else ["list", *inner]
        if kind == "partial":  # ∂₂∂₁f(x, y): by the second and the first argument
            places = [int("".join(SUBSCRIPT[c] for c in p)) for p in self.take()[1:].split("∂")]
            name = self.take()
            self.take("(")
            args = self.arguments()
            return [*(["partial"] if name in self.functions else ["opaque", "partial_derivative"]), name, ["list", *(places.count(k + 1) for k in range(len(args)))], *args]
        if kind != "name":
            raise Unreadable(f"unexpected {text!r}")
        self.take()
        if self.verin and self.peek()[1] == "↦":
            self.take()
            return ["opaque", "function", text, self.disjunction()]
        primes = sum(" ′″‴⁗".index(c) for c in self.take()) if self.peek()[0] == "prime" else 0
        if self.peek()[1] == "(" and self.tight():
            self.take()
            return self.call(text, primes)
        if text in CONSTANTS:
            return ["const", text]
        if self.verin and text == "complex_infinity":
            return ["const", "zoo"]
        return text

    def call(self, name, primes):
        if self.verin and name == "Piecewise":
            pairs = []
            while self.peek()[1] != ")":
                if pairs:
                    self.take(",")
                if self.peek()[1] == "otherwise":
                    self.take(); self.take("=")
                    pairs.append(["list", self.disjunction(), ["const", "true"]])
                else:
                    pairs.append(self.atom())
            self.take(")")
            return ["piecewise", *pairs]
        args = self.arguments()
        if primes and name not in self.functions:
            return ["opaque", "derivative_of", name, primes, *args]  # of a function that is known, such as zeta
        if self.verin:
            name = VERIN.get(name, name)
            if name in ("lambert_w", "polylog", "polygamma", "gamma_upper", "gamma_lower"):  # the order comes last in Verin's text
                args = args[::-1]
            if name == "zeta" and len(args) == 2:
                return ["hurwitz_zeta", *args]
            if name in ("integral", "sum", "product") and len(args) == 3 and value_is(args[2], "list"):
                args = [*args[:2], *args[2][1:]]
            if name in ("integral", "sum", "product") and len(args) == 3 and value_is(args[0], "opaque") and args[0][1] == "function":
                args = [args[0][3], args[0][2], *args[1][1:]]  # integral((t ↦ body), (a, b), (ℝ,))
            if name == "matrix":
                args = [["list", *row[1:]] for row in args]
            if name not in HEADS and name not in self.functions:
                return ["opaque", name, *args]
        if name in self.functions:
            value = ["call", name, *args]
            return ["derivative", value, args[0], primes] if primes else value
        if name not in HEADS or name in ("call", "const", "opaque"):
            raise Unreadable(f"unknown function {name!r}")
        low, high = HEADS[name]
        if len(args) < low or (high is not None and len(args) > high):
            raise Unreadable(f"{name} takes {low} to {high} arguments, not {len(args)}")
        return [name, *args]


def value_is(value, head):
    return isinstance(value, list) and value[0] == head


def parse(text, functions=(), reader="neutral"):
    try:
        return Reader(text, reader, functions).all()
    except (Unreadable, IndexError) as error:
        raise Unreadable(f"{error} in {text[:300]!r}") from None


def show(e, level=0):
    """The text form; `parse(show(e)) == e` for every tree that `parse` makes."""
    def wrap(text, own):
        return f"({text})" if own < level else text
    if isinstance(e, int):
        return wrap(str(e), 4) if e < 0 else str(e)
    if isinstance(e, str):
        return e
    head, *a = e
    if head == "const" or head == "decimal":
        return a[0]
    if head == "ref":
        return "@" + a[0]
    if head == "call":
        return f"{a[0]}({', '.join(map(show, a[1:]))})"
    if head == "list":
        return f"[{', '.join(map(show, a))}]"
    if head in ("or", "and") and len(a) > 1:
        own = -3 if head == "or" else -2
        return wrap(f" {head} ".join(show(x, own + 1) for x in a), own)
    if head == "not":
        return wrap("not " + show(a[0], -1), -1)
    sign = {"eq": "=", "ne": "!=", "lt": "<", "le": "<=", "gt": ">", "ge": ">="}.get(head)
    if sign:
        return wrap(f"{show(a[0], 2)} {sign} {show(a[1], 2)}", 1)
    if head == "add":
        return wrap(" + ".join([show(a[0], 3 if value_is(a[0], "add") else 2), *(show(x, 3) for x in a[1:])]), 2)
    if head == "subtract":
        return wrap(f"{show(a[0], 2)} - {show(a[1], 3)}", 2)
    if head == "multiply":
        return wrap("*".join([show(a[0], 4 if value_is(a[0], "multiply") else 3), *(show(x, 4) for x in a[1:])]), 3)
    if head == "divide":
        return wrap(f"{show(a[0], 3)}/{show(a[1], 4)}", 3)
    if head == "negate":
        inner = show(a[0], 4)
        return wrap(f"-({inner})" if inner[0].isdigit() and isinstance(a[0], int) else f"-{inner}", 4)
    if head == "power":
        return wrap(f"{show(a[0], 6)}^{show(a[1], 4)}", 5)
    return f"{head}({', '.join(map(show, a))})"


def walk(e):
    yield e
    if isinstance(e, list) and e[0] not in ("const", "decimal", "ref"):
        for x in e[1:]:
            yield from walk(x)


def heads(e):
    return {x[0] for x in walk(e) if isinstance(x, list)}


if __name__ == "__main__":
    for s in ("-x^2 + 3*x - 1/2", "(a + b)*c/(d*f)", "x^(1/3)", "-(2)", "(-2)^x", "-2*x", "a - (b + c)", "(a*b)*c", "a*(b*c)",
              "x > 0 and not (y = 1 or z != 2)", "sin(x)^2", "y(t)", "derivative(y(t), t, 2) + y(t) = 0", "2^-x", "a/(b/c)", "(a/b)/c",
              "(x^2)^3", "[1, [2, x]]", "@s1 + 1", "0.25*x", "-oo", "x + (y + z)", "(-x)^2", "a*-b"):
        t = parse(s, ("y",))
        assert parse(show(t), ("y",)) == t, (s, t, show(t))
    for s in ("-3·x/(2·y)", "1  (x ≠ 0)", "√(-4·a·c)/2", "-√5/2 + 1/2", "FiniteSet(-√2, √2)", "Piecewise((0, n < 1), otherwise=n·(n + 1)/2)",
              "ImageSet(_0·π, _0)", "|a - b|", "x⁻²", "qz^(2/3)", "solve((q(t) + q″(t) = 0,), (q,))", "root((t ↦ -t + t⁵ - 1), 0)", "ImageSet((t ↦ _0·exp(t)), _0)",
              "matrix((-2/(x - 4), 1), (1, 2))  (-x + 4 ≠ 0)", "integral(exp(-x²), x, (-∞, ∞))", "(FiniteSet(0)  (qa ≠ 0))", "2·x²  (x ≠ 0)"):
        print(s, "=>", parse(s, ("q",), "verin"))

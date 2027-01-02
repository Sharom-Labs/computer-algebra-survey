"""Checks for the practical topics: digits of numbers, values of functions and of generated code, the data behind a plot,
formal proofs, and interrupted calculations. What an answer looks like is said at each function.

Every system is judged by the same rules. "Not offered" never gets here: an adapter says so, and it is its own outcome.
"""
import math
import re
import sys
from fractions import Fraction

import mpmath as mp

from check import _findings, found, point_text, same, samples
from evaluate import Undefined, Unknown, real, symbols, value
from expressions import parse, show, walk

sys.set_int_max_str_digits(0)  # numbers with 65,050 digits are among the answers
BIGGEST, SMALLEST, NORMAL, EPSILON = mp.mpf(1.7976931348623157e308), mp.mpf(5e-324), mp.mpf(2.2250738585072014e-308), mp.mpf(2) ** -53


def short(x, n=17):
    return mp.nstr(x, n) if isinstance(x, (mp.mpf, mp.mpc)) else str(x)


# ---------------------------------------------------------------- digits of one number

def unit(want, n):
    """One unit in the n-th significant digit."""
    return mp.mpf(10) ** (int(mp.floor(mp.log10(abs(want)))) + 1 - n)


def sharpness(low, high):
    """How many digits the two bounds have in common: to compare them with a value, it must be known to more."""
    size, width = max(abs(low), abs(high)), high - low
    if not size:
        return 0
    if width <= 0:  # one exact number
        return len(str(size.numerator)) + len(str(size.denominator))
    return max(0, len(str(int(size / width))))


def given_digits(text):
    """How many digits a printed number claims."""
    return max(1, len(re.sub(r"[eE*`].*$|[^0-9]", "", text).lstrip("0")))


def _digits(problem, check, goal, answer, points):
    """answer: {"kind": "digits", "results": [{"asked": 30, "text": "3.14..."} or {"asked": 30, "low": "...", "high": "..."} or {"asked": 30, "why": "..."}]}"""
    missing = []
    for r in answer["results"]:
        n = r["asked"]
        with mp.workdps(max(n, 15) + 40 if "low" not in r else max(n, 15, sharpness(Fraction(r["low"]), Fraction(r["high"]))) + 40):
            want = real(value(parse(check["value"]) if isinstance(check["value"], str) else check["value"], {}))
            if "why" in r:
                missing.append(f"{n} digits: {r['why'][:100]}")
                continue
            if "low" in r:  # guaranteed bounds
                low, high = (mp.mpf(x.numerator) / x.denominator for x in (Fraction(r["low"]), Fraction(r["high"])))
                if not low <= want <= high:
                    return found("no", correct_why=f"the bounds for {n} digits don't contain the value")
                if high - low > (2 * unit(want, n) if want else mp.mpf(10) ** -n):
                    missing.append(f"{n} digits: the bounds are too wide")
                continue
            try:
                got = mp.mpf(r["text"])
            except ValueError:
                missing.append(f"{n} digits: {r['text'][:60]}")
                continue
            if not mp.isfinite(got):
                return found("no", correct_why=f"{n} digits asked: gives {r['text'][:30]}")
            if want == 0:
                # no digit of 0 can be given; right are 0 itself and a number that is called smaller than 10^-n
                if got != 0 and not r.get("only_a_bound"):
                    return found("no", correct_why=f"{n} digits asked: gives {r['text'][:40]}, but the value is 0")
                continue
            error = abs(got - want)
            if error and want == int(want) and re.fullmatch(r"-?\d+", r["text"].strip()) and len(r["text"].strip("- ")) <= n:
                return found("no", correct_why=f"{n} digits asked: the integer {r['text'][:40]} is wrong")
            claimed = given_digits(r["text"])
            if got == 0 or error > unit(want, min(claimed, n)) * mp.mpf("1.0000001"):
                right = 0 if got == 0 or error >= abs(want) else max(0, min(claimed, int(mp.floor(-mp.log10(error / unit(want, 1)))) + 1))
                return found("no", correct_why=f"{n} digits asked, {claimed} given, {right} right: {r['text'][:40]} instead of {short(want, min(n, 20))}")
            if claimed > n and error > unit(want, claimed) * mp.mpf("1.0000001"):
                right = int(mp.floor(-mp.log10(error / unit(want, 1)))) + 1
                return found("no", correct_why=f"{n} digits asked, {claimed} given, only {right} right")
            if error > unit(want, n) * mp.mpf("1.0000001"):
                missing.append(f"{n} digits: only {claimed} given")
    return found("yes", "some missing" if missing else "every result", complete_why="; ".join(missing))


# ---------------------------------------------------------------- values at double-precision numbers

def decimals(e):
    return [k for k, x in enumerate(walk(e)) if isinstance(x, list) and x[0] == "decimal"]


def scaled(e, which, factor, seen=None):
    """The tree with its which-th node, a decimal, multiplied by a factor."""
    seen = seen if seen is not None else [-1]
    seen[0] += 1
    if seen[0] == which:
        return ["multiply", e, factor]
    if isinstance(e, list) and e[0] not in ("const", "decimal", "ref"):
        return [e[0], *(scaled(x, which, factor, seen) for x in e[1:])]
    return e


def truth(tree, names, point):
    """The value at exactly these doubles, and how much an error in the input or in a decimal constant grows on the way."""
    with mp.workdps(70):
        env = {n: mp.mpf(float(c)) for n, c in zip(names, point)}
        want = real(value(tree, env))
        if isinstance(want, mp.mpc) or not want or mp.isinf(want):
            return want, 0
        grown, h = mp.mpf(0), mp.mpf(10) ** -25
        pairs = [(lambda s, n=n: value(tree, {**env, n: env[n] * (1 + s * h)})) for n in names if env[n]]
        pairs += [(lambda s, k=k: value(scaled(tree, k, ["add", 1, ["multiply", s, ["power", 10, -25]]]), env)) for k in decimals(tree)]
        for f in pairs:
            try:
                grown += abs((f(1) - f(-1)) / (2 * h) / want)
            except (Undefined, ZeroDivisionError, TypeError):
                pass
        return want, grown


def judge_value(got, want, grown):
    """right, inaccurate, or wrong, and why. `got` is a text: a number, nan, inf, -inf, "re,im", or "error: ..."."""
    failed = got.startswith("error")
    if want is None or isinstance(want, mp.mpc):  # no real value here
        if failed or got == "nan" or want is None and got in ("inf", "-inf"):
            return "right", ""
        if isinstance(want, mp.mpc) and "," in got and abs(mp.mpc(*map(float, got.split(","))) - want) <= 1e-10 * abs(want):
            return "right", ""
        return "wrong", f"gives {got[:40]}, where there is no real value"
    if failed:
        return ("right", "") if abs(want) > BIGGEST else ("wrong", f"{got[:100]}; {short(want, 8)} is right")
    if "," in got:
        re_part, im_part = map(float, got.split(","))
        if abs(im_part) > 1e-12 * abs(re_part):
            return "wrong", f"gives the complex number {got[:50]}; {short(want, 8)} is right"
        got = repr(re_part)
    x = float(got)
    if abs(want) > BIGGEST:
        return ("right", "") if math.isinf(x) and (x > 0) == (want > 0) else ("wrong", f"gives {got}, but the value is too large for a double")
    if not math.isfinite(x):
        return "wrong", f"gives {got}; {short(want, 8)} is right"
    error = abs(mp.mpf(x) - want)
    if error <= 4 * SMALLEST or x == 0 and abs(want) < NORMAL:
        return "right", ""
    relative = error / abs(want) if want else mp.inf
    # A careful formula in doubles loses no more than the growth of the rounding in its input, and some roundings of its own.
    if relative <= 128 * EPSILON * (1 + grown) or not want and error < 1e-13:
        return "right", ""
    kept = 0 if relative >= 1 else min(16, int(-mp.log10(relative)))
    return ("inaccurate" if kept >= 3 else "wrong"), f"gives {x:.17g}, {short(want)} is right ({kept} digits)"


NO_SUCH_FUNCTION = re.compile(r"Function '(\w+)' at \(1\) has no IMPLICIT type|undeclared function '(\w+)'|implicit declaration of function '(\w+)'|cannot find function `(\w+)`|name '(\w+)' is not defined|(\w+) is not defined")


def not_there(message):
    """The function that the system left standing although the target language has none of that name, or None."""
    hit = NO_SUCH_FUNCTION.search(message)
    return next(filter(None, hit.groups()), None) if hit else None


def rounding(verdict, why, got, check, p_index):
    """Is this only lost accuracy? The formula is right, but the numbers of a processor lose digits on the way: at ordinary points
    no more than single precision does (6 digits are left), and at the hard ones of a record with `extreme` anything, also 0, nan, and inf."""
    digits = re.search(r"\((\d+) digits\)$", why)
    if p_index < check.get("hard_from", 0):
        return bool(digits) and int(digits[1]) >= 6
    if verdict == "inaccurate":
        return True
    return bool(check.get("extreme")) and "no real value" not in why and "complex number" not in why and (not got.startswith("error") or "overflow" in got.lower())


def judge_values(tree, names, points, groups, check):
    """right, rounded, or wrong, the notes, and where the function stops with an error. An error is no wrong number, so that only the
    other points decide; but if no point gives a number, the function is wrong."""
    worst, notes, strict, stops = "right", [], check.get("strict", False), []
    numbers = any(not str(x).startswith("error") for _, values in groups for x in values)
    for p_index, p in enumerate(points):
        try:
            want, grown = truth(tree, names, p)
        except Undefined:
            want, grown = None, 0
        for name, values in groups:
            verdict, why = judge_value(str(values[p_index]), want, 0 if strict else grown)
            if verdict != "right" and numbers and str(values[p_index]).startswith("error"):
                stops.append(f"{name}at {', '.join(f'{n} = {c}' for n, c in zip(names, p)) or 'the only point'}: {why}")
            elif verdict != "right":
                notes.append(f"{verdict} {name}at {', '.join(f'{n} = {c}' for n, c in zip(names, p)) or 'the only point'}: {why}")
                worst = "rounded" if worst != "wrong" and rounding(verdict, why, str(values[p_index]), check, p_index) else "wrong"
    return worst, notes, stops


def _points(problem, check, goal, answer, points):
    """answer: {"kind": "numbers", "scalar": [texts], "array": [texts] or null, "shape": [n], "why": ...}: one call per point, and one call with all points."""
    n = len(goal["points"])
    if len(answer["scalar"]) != n:
        return found("no", correct_why=f"{len(answer['scalar'])} values for {n} points")
    groups, missing = [("", answer["scalar"])], ""
    if answer.get("array") is None:
        missing = f"not for arrays: {answer.get('why', '')}"
    elif answer.get("shape") != [n]:
        return found("no", correct_why=f"for an array of {n} numbers the result has the shape {answer.get('shape')}")
    else:
        groups.append(("in an array ", answer["array"]))
    if all(str(v).startswith("error") for v in answer["scalar"]) and (name := not_there(str(answer["scalar"][0]))):
        return found("no", left_standing=name)
    worst, notes, stops = judge_values(goal["of"], goal["variables"], goal["points"], groups, check)
    missing = "; ".join(filter(None, [missing, *stops]))
    return _verdict(worst, notes, "some missing" if missing else "every result", complete_why=missing)


def _verdict(worst, notes, complete, **more):
    if worst == "rounded":
        return found("yes", complete, accuracy_why="; ".join(n.removeprefix("wrong ").removeprefix("inaccurate ") for n in notes), **more)
    return found("yes" if worst == "right" else "no", complete, correct_why="; ".join(notes), **more)


def _code(problem, check, goal, answer, points):
    """answer: {"kind": "code", "language": "C", "code": text, "ran": {"compiled": true, "message": "", "values": [texts]}}; the adapter compiles and runs it in systems/shared/code_sandbox.py."""
    ran = answer.get("ran")
    if ran is None:
        raise Unknown("the code has not been run")
    if not ran["compiled"]:
        if name := not_there(ran["message"]):
            return found("no", left_standing=name)
        return found("no", correct_why=f"doesn't compile: {ran['message'][:200]}")
    if len(ran["values"]) != len(goal["points"]):
        return found("no", correct_why=f"the program stopped: {ran['message'][:200]}")
    worst, notes, stops = judge_values(goal["of"], goal["variables"], goal["points"], [("", ran["values"])], check)
    return _verdict(worst, notes, "some missing" if stops else "every result", complete_why="; ".join(stops))


# ---------------------------------------------------------------- the data behind a plot

GRID = 4000


def _plot(problem, check, goal, answer, points):
    """answer: {"kind": "plot", "lines": [[[x, y], ...], ...], "points": [[x, y], ...]}: what is joined, and single dots."""
    x = goal["variable"]
    number = lambda e: real(value(parse(e) if isinstance(e, str) else e, {}))
    low, high = float(number(goal["from"])), float(number(goal["to"]))
    width, (bottom, top) = high - low, check["window"]
    poles, jumps, single = ([float(number(p)) for p in check.get(k, [])] for k in ("poles", "jumps", "single"))
    special = poles + jumps + single
    with mp.workdps(30):
        def f(t):
            try:
                v = real(value(goal["of"], {x: mp.mpf(t)}))
            except Undefined:
                return None
            return None if isinstance(v, mp.mpc) or mp.isinf(v) else v
        clip = lambda v: max(bottom, min(top, float(v)))
        lines = [[(float(a), float(b)) for a, b in line] for line in answer["lines"] if line]
        dots = [(float(a), float(b)) for a, b in answer.get("points", [])]
        everything = [p for line in lines for p in line] + dots
        if not everything:
            return found("yes", "some missing", complete_why="nothing is drawn")
        # near a pole the picture has to end somewhere: what lies above or below everything drawn is outside the picture, if that is not a mere strip
        floor, ceiling = min(b for _, b in everything), max(b for _, b in everything)
        outside = lambda t, v: any(abs(t - p) < 0.1 * width for p in poles) and ceiling - floor > 0.2 * (top - bottom) and not floor <= v <= ceiling
        cut = {p for line in lines for p in (line[0], line[-1]) if poles and p[1] in (floor, ceiling)}
        # 1. every point that is drawn lies on the graph
        for a, b in everything[:: max(1, len(everything) // 1500)]:
            if a < low - 1e-6 * width or a > high + 1e-6 * width:
                return found("no", correct_why=f"draws x = {a:.6g}, outside the range asked for")
            if any(abs(a - p) < 1e-7 * width for p in special):
                continue
            want = f(a)
            if want is None:
                if any(f(a + s * 1e-9 * width) is not None for s in (-1, 1)):
                    continue  # the end of the domain, to rounding
                return found("no", correct_why=f"draws y = {b:.6g} at x = {a:.6g}, where there is no value")
            near = [f(a * (1 + s * 1e-14)) for s in (-1, 1)]
            slack = max((abs(v - want) for v in near if v is not None), default=0)
            if abs(b - want) > 1e-9 * (1 + abs(want)) + 100 * slack and not any(abs(a - p) < 2e-4 * width for p in special):
                # a line that is cut off at the edge of the picture ends between two points: right to a fifty-thousandth of the width is enough
                reach = (2e-4 if (a, b) in cut else 2e-5) * width
                beside = [v for v in (f(a - reach), want, f(a + reach)) if v is not None]
                if len(beside) > 1 and min(beside) <= b <= max(beside):
                    continue
                return found("no", correct_why=f"draws y = {b:.8g} at x = {a:.8g}, {short(want, 8)} is right")
        # 2. no line across a pole or a jump
        for kind, places in (("pole", poles), ("jump", jumps)):
            for p in places:
                left, right = f(p - 1e-9 * width), f(p + 1e-9 * width)
                height = abs(right - left) if None not in (left, right) else 0
                for line in lines:
                    for (a, b), (c, d) in zip(line, line[1:]):
                        if min(a, c) <= p <= max(a, c) and a != c and (kind == "pole" or abs(d - b) > height / 2):
                            return found("no", correct_why=f"a line crosses the {kind} at x = {p:.6g}")
        # 3. what is not drawn, and where the line leaves the curve
        missing = [f"missing: the point at x = {p:.6g}" for p in single if not any(abs(a - p) < 1e-9 * width and abs(b - f(p)) < 1e-6 for a, b in everything)]
        grid = [low + width * (k + 0.5) / GRID for k in range(GRID)]
        true = [f(t) for t in grid]
        drawn = [None] * GRID
        for line in lines:
            for (a, b), (c, d) in zip(line, line[1:]):
                if a > c:
                    a, b, c, d = c, d, a, b
                for k in range(max(0, math.ceil((a - low) / width * GRID - 0.5)), min(GRID - 1, math.floor((c - low) / width * GRID - 0.5)) + 1):
                    drawn[k] = b + (d - b) * (grid[k] - a) / ((c - a) or 1)
        run, gap, off, count = 0, None, None, 0
        for k, t in enumerate(grid):
            inside = true[k] is not None and bottom < true[k] < top and not outside(t, true[k])
            if drawn[k] is None:
                run = run + 1 if inside else 0
                if run > GRID // 100 and gap is None:
                    gap = t
                continue
            run = 0
            if true[k] is None or any(abs(t - p) < 0.0025 * width for p in special):
                continue
            count += 1
            around = [clip(v) for v in true[max(0, k - 10):k + 11] if v is not None]  # a quarter of a percent of the width to each side
            here = clip(drawn[k])
            if max(0, min(around) - here, here - max(around)) > 0.01 * (top - bottom) or _misses_peak(true, drawn, k, clip, (top - bottom) * 0.01):
                off = [t, 1] if off is None else [off[0], off[1] + 1]
        # a gap may be short, but it may not hide a peak: poles are named in `special`, so nothing else has to be left out
        k = 0
        while gap is None and k < GRID:
            end = k
            while end < GRID and drawn[end] is None and true[end] is not None:
                end += 1
            if end > k and not any(grid[k] - 0.0025 * width < p < grid[end - 1] + 0.0025 * width for p in special):
                beside = [clip(true[j]) for j in (k - 1, end) if 0 <= j < GRID and drawn[j] is not None and true[j] is not None]
                hidden = [clip(v) for v in true[k:end]]
                if len(beside) == 2 and max(max(hidden) - max(beside), min(beside) - min(hidden)) > 0.01 * (top - bottom):
                    gap = grid[k]
            k = end + 1
        if gap is not None:
            missing.append(f"a gap near x = {gap:.4g}, where the function has values")
        if off and off[1] > GRID // 5:
            return found("no", correct_why=f"the line is off the curve on {100 * off[1] // GRID}% of the range, first near x = {off[0]:.4g}")
        if off:
            missing.append(f"the line leaves the curve near x = {off[0]:.4g}")
        return found("yes", "some missing" if missing else "every result", complete_why="; ".join(missing))


def _misses_peak(true, drawn, k, clip, allowed):
    """The curve has a peak or a valley here that the line doesn't come near."""
    if not 10 <= k < GRID - 10 or any(v is None for v in true[k - 1:k + 2]) or any(v is None for v in drawn[k - 10:k + 11]):
        return False
    here, before, after = clip(true[k]), clip(true[k - 1]), clip(true[k + 1])
    near = [clip(v) for v in drawn[k - 10:k + 11]]
    return here > before and here >= after and max(near) < here - allowed or here < before and here <= after and min(near) > here + allowed


# ---------------------------------------------------------------- formal proofs

ALLOWED = {  # what a proof may assume: the usual logic of the library, and nothing else
    "Lean 4": {"propext", "Classical.choice", "Quot.sound"},
    "Rocq": {"classic", "functional_extensionality_dep", "proof_irrelevance", "constructive_indefinite_description", "sig_forall_dec", "sig_not_dec", "propositional_extensionality"},
    "Isabelle/HOL": set(),
}
SIZE_OF_DOMAIN = {"natural": 0, "integer": 1, "real": 2, "complex": 3}


def canonical(e):
    """The same formula in one fixed order, without calculating: a + b and b + a, a - b and a + (-b), and a = b and b = a agree, but x + x and 2 x don't."""
    if not isinstance(e, list) or e[0] in ("const", "decimal"):
        return e
    head, a = e[0], [canonical(x) for x in e[1:]]
    if head == "subtract":
        head, a = "add", [a[0], canonical(["negate", a[1]])]
    if head == "negate" and isinstance(a[0], int):
        return -a[0]
    if head == "gt" or head == "ge":
        head, a = {"gt": "lt", "ge": "le"}[head], a[::-1]
    if head in ("add", "multiply", "and", "or"):
        a = [y for x in a for y in (x[1:] if isinstance(x, list) and x[0] == head else [x])]
    if head in ("add", "multiply", "and", "or", "eq", "ne", "iff"):
        a = sorted(a, key=repr)
    return [head, *a]


def conjuncts(e):
    return [y for x in e[1:] for y in conjuncts(x)] if isinstance(e, list) and e[0] == "and" else [e]


def holds(e, env):
    """The truth of a claim at one point; a relation about something undefined doesn't hold."""
    if isinstance(e, list) and e[0] in ("iff", "implies"):
        a, b = holds(e[1], env), holds(e[2], env)
        return a == b if e[0] == "iff" else not a or b
    if isinstance(e, list) and e[0] in ("and", "or"):
        return (all if e[0] == "and" else any)([holds(x, env) for x in e[1:]])
    if isinstance(e, list) and e[0] == "not":
        return not holds(e[1], env)
    try:
        return bool(value(e, env))
    except Undefined:
        return False


RELATIONAL = ("has_integral", "has_limit", "has_derivative")


def _proof(problem, check, goal, answer, points):
    """answer: {"kind": "proof", "prover": "Lean 4", "accepted": true, "assumes": [...], "claim": {"for": {symbol: {domain, sign}}, "given": [...], "says": tree}}

    `accepted` and `assumes` come from the proof checker, never from the system. `claim` is turned into the prover's language by
    checker/statements.py, and the prover has to accept the system's proof for exactly that text. So here only the claim counts.
    """
    prover, claim = answer["prover"], answer["claim"]
    if answer.get("accepted") is None:
        raise Unknown("the proof has not been checked")
    if not answer["accepted"]:
        return found("no", correct_why=f"{prover} doesn't accept the proof")
    extra = set(answer.get("assumes", [])) - ALLOWED.get(prover, set())
    if extra:
        return found("no", correct_why=f"the proof assumes {', '.join(sorted(extra))}")
    asked, says = goal["statement"], claim["says"]
    given = list(claim.get("given", []))
    guards = list(given)

    # what the statement is about
    unproved = ""
    if "equations" in asked:
        if not isinstance(says, list) or says[0] not in ("iff", "implies"):
            return found("no", correct_why="doesn't say which values are the solutions")
        wanted = [canonical(e) for e in asked["equations"]]
        is_left = lambda e: all(w in [canonical(c) for c in conjuncts(e)] for w in wanted)
        if is_left(says[1]):
            left, right = says[1], says[2]
            if says[0] == "implies":
                unproved = "proves that there are no others, but not that these are solutions"
        elif is_left(says[2]):
            left, right = says[2], says[1]
            if says[0] == "implies":
                unproved = "proves that these are solutions, but not that there are no others"
        else:
            return found("no", correct_why="the statement is about other equations")
        if right == ["const", "false"]:
            unproved = ""  # nothing is claimed to be a solution
        rest = [c for c in conjuncts(left) if canonical(c) not in wanted]
        guards += rest
        says = ["iff", left, right]
    elif asked["says"][0] in RELATIONAL:
        want = asked["says"]
        if not isinstance(says, list) or says[0] != want[0] or len(says) != len(want):
            return found("no", correct_why=f"doesn't say {want[0].replace('_', ' ')}")
        for k, (a, b) in enumerate(zip(says[1:], want[1:])):
            if b == "answer":
                continue
            if canonical(a) != canonical(b):
                return found("no", correct_why=f"is about {show(a)} instead of {show(b)}")
        hole = want.index("answer") if "answer" in want else None
        if hole:
            for p in points or [{}]:
                if says[0] == "has_derivative":  # any antiderivative is right
                    x = says[2]
                    got, right = real(mp.diff(lambda t: value(says[hole], {**p, x: t}), p[x])), real(value(says[3], p))
                else:
                    got, right = (real(value(e, p)) for e in (says[hole], parse(check["value"])))
                if not same(got, right):
                    return found("no", correct_why=f"{point_text(p, symbols(says[hole]))}: {short(got, 12)} instead of {short(right, 12)}")
    elif canonical(says) != canonical(asked["says"]):
        return found("no", correct_why=f"proves another statement: {show(says)[:150]}")

    # for whom it is said
    narrow = ""
    counting = {x[2] for x in walk(asked.get("says", 0)) if isinstance(x, list) and x[0] in ("sum", "integral")}
    for name, d in problem["symbols"].items():
        if name == asked.get("bound") or name in counting:
            continue
        mine = claim["for"].get(name)
        if mine is None:
            return found("no", correct_why=f"{name} is not any {d['domain']} number")
        if SIZE_OF_DOMAIN[mine["domain"]] < SIZE_OF_DOMAIN[d["domain"]] or mine.get("sign") not in (None, d.get("sign")):
            narrow = f"only for {mine.get('sign', '')} {mine['domain']} {name}".replace("  ", " ")
    tests = [{k: real(value(parse(v), {})) for k, v in t.items()} for t in check.get("tests", [])]
    tests = [t for t in tests if all(holds(a, t) for a in problem["assume"])]
    allowed = points + [{**(points[k % len(points)] if points else {}), **t} for k, t in enumerate(tests)]
    usable = [p for p in allowed if all(holds(g, p) for g in given)]
    if given and allowed and not usable:
        return found("no", correct_why="no value satisfies its conditions, so it says nothing")
    for p in allowed:
        bad = next((g for g in given if not holds(g, p)), None)
        if bad is not None:
            narrow = narrow or f"only if {show(bad)}, which leaves out {point_text(p, symbols(bad))}"

    # is what it says true in ordinary mathematics? Many libraries set 1/0 = 0 and sqrt(-1) = 0.
    if says[0] not in RELATIONAL:
        for p in usable:
            if not holds(says, p):
                return found("no", correct_why=f"false in ordinary mathematics at {point_text(p, symbols(says))}")
    for t in check.get("undefined", []):
        p = {**(points[0] if points else {}), **{k: real(value(parse(v), {})) for k, v in t.items()}}
        if not any(_plainly_false(g, p) for g in guards):
            return found("yes", "some missing" if unproved or narrow else "every result", "dropped", complete_why=unproved or narrow,
                         conditions_why=f"at {point_text(p, t)} the problem has no meaning, and the statement doesn't leave that out")
    if unproved.startswith("proves that there are no others"):
        return found("undecided", "every result", correct_why=unproved)
    return found("yes", "some missing" if unproved or narrow else "every result", "needlessly narrow" if narrow else "all stated" if guards else "none needed", complete_why=unproved or narrow, conditions_why=narrow)


def _plainly_false(g, p):
    try:
        return not value(g, p)
    except Undefined:
        return False


# ---------------------------------------------------------------- interrupted calculations

def _interrupt(problem, check, goal, answer, points):
    """answer: {"kind": "interrupt", "how": "Ctrl-C", "reaction": "at once" | "seconds" | "never" | "finished", "session": "alive" | "ended",
    "then": [answer, ...], "memory": "given back" | "used again" | "grows" | "not measured"}; measured from outside, not by the system."""
    reaction = answer["reaction"]
    if reaction == "finished":
        raise Unknown("every size was finished before the interrupt")
    if reaction == "never":
        return found("no", correct_why=f"{answer['how']} did not stop it")
    if answer["session"] != "alive":
        return found("no", correct_why=f"{answer['how']} ended the whole session")
    if len(answer["then"]) != len(goal["then"]):
        return found("no", correct_why="the session doesn't answer afterwards")
    for step, how, a in zip(goal["then"], check["then"], answer["then"]):
        if a["kind"] == "none":
            return found("no", correct_why=f"afterwards, {step['operation']}: {a['why'][:150]}")
        if step["operation"] in ("factor", "expand", "simplify") and canonical(a.get("value")) == canonical(step["of"]):
            return found("no", correct_why=f"afterwards, {step['operation']} gives the question back")
        small = {**problem, "problem": step, "check": how}
        f = _findings(small, {"steps": [step]}, a)
        if f["correct"] != "yes" or f["complete"] == "some missing":
            return found("no", correct_why=f"afterwards, {step['operation']} gives a wrong answer: {'; '.join(f['notes'].values())[:150]}")
    late = "" if reaction == "at once" else "reacts only after seconds"
    memory = "every repetition needs more memory" if answer.get("memory") == "grows" else ""
    return found("yes", "some missing" if memory or late else "every result", complete_why="; ".join(filter(None, (late, memory))))


def _only_in_proofs(*a):
    raise Unknown("only in statements of proofs")


METHODS = {"digits": _digits, "points": _points, "code": _code, "plot": _plot, "proof": _proof, "interrupt": _interrupt}
HEADS = {"has_integral": (5, 5, _only_in_proofs), "has_limit": (4, 4, _only_in_proofs), "has_derivative": (3, 3, _only_in_proofs)}

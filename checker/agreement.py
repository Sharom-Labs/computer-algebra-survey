"""Problems for which nobody knows the right answer: what do independent systems say? See RULES.md, "Problems without a known answer"."""
import extend  # noqa: F401  (all kinds of checks)
from evaluate import Undefined, Unknown
from expressions import parse, show, walk
from report import findings, size, unevaluated

ONE_VOICE = {"bela": "sympy"}  # systems that follow another one, or share its code
# Two systems without Mathematica aren't enough: SymPy and Maxima both give 0 for the residue of exp(z - 1/z) at 0 (2.9.2180).


def value_of(r):
    steps = r["raw"].get("steps") or [{}]
    return steps[-1]["value"] if r["outcome"] == "answered" and steps[-1].get("kind") == "value" else None


def plain(p, e):
    """Can this answer stand in a record? It has to be a finished formula without a condition."""
    if unevaluated(e) or any(isinstance(x, list) and x[0] == "opaque" for x in walk(e)):
        return False
    try:
        return parse(show(e), p["functions"]) == e
    except (ValueError, KeyError, SyntaxError):
        return False


SHORTEST = "Every answer is compared with the question by numbers. The shortest right one so far comes from "


def shortest(p, rows):
    """Simplifying: every equal form is correct, and the shortest correct one that any system gave says how short it can be."""
    way, question = p["ways"][0], show(p["problem"]["of"])
    trial, right = {**p, "check": {"method": "equals", "value": question}}, []
    for system, name, r in rows:
        e = value_of(r)
        if e is not None and plain(p, e):
            f = findings(trial, {**way, "check": trial["check"]}, r["raw"]["steps"][-1])
            if f["correct"] == "yes" and f["conditions"] != "dropped":
                right.append((size(e), show(e), name, ONE_VOICE.get(system, system)))
    if len({voice for *_, voice in right}) < 2:
        return "too few systems", None, "; ".join(f"{name}: {text[:150]}" for _, text, name, _ in right)
    best = min(right)
    return "settled", best[1], f"{SHORTEST}{' and '.join(name for n, _, name, _ in right if n == best[0])}."


def settled(p, rows):
    """("settled", the answer as a text, who agrees), or ("differ" or "too few systems" or "no answer", None, what there is)."""
    if p["problem"]["operation"] == "simplify":
        return shortest(p, rows)
    given = [(ONE_VOICE.get(s, s), name, value_of(r), r) for s, name, r in rows if value_of(r) is not None]
    if not given:
        return "no answer", None, "no system gives a formula"
    way, best = p["ways"][0], ("too few systems", None, "; ".join(f"{name}: {r['answer'][:150]}" for _, name, _, r in given))
    for voice, name, e, _ in sorted(given, key=lambda g: size(g[2])):
        if not plain(p, e):
            continue
        trial = {**p, "check": {"method": "equals", "value": show(e)}}
        same, other = {voice: [name]}, []
        for v, n, _, r in given:
            if n == name:
                continue
            try:
                f = findings(trial, {**way, "check": trial["check"]}, r["raw"]["steps"][-1])
            except (Undefined, Unknown, ArithmeticError, ValueError, TypeError):
                continue
            if f["correct"] == "yes" and f["conditions"] != "dropped":
                same.setdefault(v, []).append(n)
            elif f["correct"] == "no" or f["conditions"] == "dropped":
                other.append(n)
        if other:
            return "differ", None, best[2]
        if len(same) > 2 or len(same) == 2 and "mathematica" in same:
            who = [n for names in same.values() for n in names]
            return "settled", show(e), f"{', '.join(who[:-1])}{',' if len(who) > 2 else ''} and {who[-1]} give the same, and no system differs."
    return best

"""Everything that is said about one answer: one field for each question, and a short summary that a fixed rule derives from them."""
import mpmath as mp

import extend  # noqa: F401  (loads checker/kinds)
from check import conditional, findings, found, reached, samples, same, tree, unevaluated, unsolved
from evaluate import Undefined, Unknown, symbols, value
from expressions import walk

ARITHMETIC = ("add", "subtract", "negate", "multiply", "divide", "power", "sqrt", "list", "matrix")
ELEMENTARY = set(ARITHMETIC) | set("exp log sin cos tan sec csc cot arcsin arccos arctan arccot sinh cosh tanh sech csch coth arsinh arcosh artanh abs sign re im conjugate arg floor ceiling "
                                   "min max real_cbrt piecewise eq ne lt le gt ge and or not const decimal factorial binomial call derivative integral sum product limit at opaque root_of".split())
# names that the systems themselves give to what they left undone; any other name that we don't know is a gap in our reader
LEFT_UNDONE = set("Integrate Integral NonElementaryIntegral Sum Product Limit Solve Reduce DSolve RSolve Minimize Maximize Resolve FindRoot Inactive solve undefined no_limit Order "
                  "FourierTransform LaplaceTransform InverseLaplaceTransform MellinTransform InverseMellinTransform ZTransform InverseZTransform BilateralZTransform InverseBilateralZTransform "
                  "Residue MaxValue MinValue AsymptoticSolve Expectation Probability ConditionSet partial_derivative derivative_of".split())
INFINITE = (["const", "oo"], ["negate", ["const", "oo"]])  # "does not converge" says the same about an integral or a sum
REWRITING = ("simplify", "trigsimp", "factor", "expand", "substitute", "compute")


def trees(answer):
    """Every expression in an answer."""
    if answer["kind"] == "value":
        return [answer["value"]]
    if answer["kind"] == "values":
        return answer["values"]
    if answer["kind"] == "solutions":
        return [x for c in answer["cases"] for s in [*c.get("solutions", []), *(f["element"] for f in c.get("families", []))] for x in s.values()] + [x for c in answer["cases"] for x in [*c.get("implicit", []), *([c["region"]] if "region" in c else [])]]
    return []


def size(e):
    """Numbers, letters, and functions in an expression. Signs, 1/x, and fractions of whole numbers count as they look, not as they are stored."""
    if isinstance(e, (int, str)):
        return 1
    head, *a = e
    if head in ("const", "decimal"):
        return 1
    if e[:2] == ["opaque", "guard"]:
        return size(e[2])  # where the formula holds is useful to know, and no clumsiness
    if head == "divide" and all(isinstance(x, int) for x in a):
        return 1
    if head == "multiply":
        return max(1, sum(size(x) for x in a if x not in (1, -1)))
    if head == "power":
        return size(a[0]) + (0 if a[1] in (-1, ["negate", 1]) else size(a[1]))
    if head == "divide" and a[0] in (1, -1):
        return 1 + size(a[1])
    inner = sum(size(x) for x in a if isinstance(x, (int, str, list)))
    return inner if head in ARITHMETIC and head != "sqrt" else inner + 1


def digits_kept(e, points):
    """How many of 16 digits are left when the answer is evaluated as it stands with 16 digits, at the worst of a few points."""
    worst = 16
    for p in points[:4]:
        try:
            right = value(e, p)
            with mp.workdps(16):
                got = value(e, {k: +x for k, x in p.items()})
        except (Undefined, Unknown, ValueError, TypeError, ArithmeticError):
            continue
        if isinstance(right, (bool, list, mp.matrix)) or mp.isinf(right) or right == 0:
            continue
        gap = abs(got - right) / abs(right)
        worst = min(worst, 16 if gap == 0 else max(0, min(16, int(-mp.log10(gap)))))
    return worst


def form(problem, way, answer, points):
    """Counted, not rated."""
    all_trees = trees(answer)
    used = [reached(x, points) for x in all_trees]
    if not used:
        return None
    check = way.get("check") or problem["check"]
    out = {"size": sum(map(size, used)), "unevaluated": sum(len(unevaluated(x)) for x in used)}
    roots = sum(1 for e in used for x in walk(e) if isinstance(x, list) and x[0] == "root_of")
    special = sorted({x[0] for e in used for x in walk(e) if isinstance(x, list)} - ELEMENTARY)
    known = tree(check["value"]) if check["method"] == "equals" and "value" in check else None
    if known is not None and answer["kind"] == "value" and not unevaluated(known):
        out["smallest_known"] = size(known)
        special = [h for h in special if not any(isinstance(x, list) and x[0] == h for x in walk(known))]
        if special:
            out["functions_not_needed"] = special
    elif special:
        out["special_functions"] = special
    if roots:
        out["root_objects"] = roots
    if any(x == ["const", "i"] for e in used for x in walk(e)) and all(d.get("domain") != "complex" for d in problem["symbols"].values()):
        try:
            if all(not isinstance(value(e, p), mp.mpc) for e in used for p in points[:4]):
                out["complex_numbers_in_a_real_answer"] = True
        except (Undefined, Unknown, ValueError, TypeError, ArithmeticError):
            pass
    if answer["kind"] == "value" and not out["unevaluated"]:
        kept = digits_kept(used[0], points)
        if kept < 12:
            out["digits_kept_of_16"] = kept
    return out


def outcome(raw, problem):
    if "stopped" in raw:
        return ("memory limit" if "memory" in raw["stopped"] else "time limit" if raw["slow"] else "crashed"), raw["stopped"]
    a = raw["steps"][-1]
    if a["kind"] == "none":
        why = a["why"]
        if why.startswith("the value does not exist") and problem["check"]["method"] != "no_limit":  # nan or Indeterminate, where there is a value
            return "says it can't", why
        if "does not exist" in why or "does not converge" in why:
            return "answered", why
        if why.startswith("not offered") and "[" in why:  # with the place where we read it
            return "not offered", why
        if why.startswith(("not supported yet", "not offered", "Unreadable")):
            return "not supported yet", why
        if why.startswith("unsolved: could not solve") or why.startswith("can't decide") or why == "Unknown":
            return "says it can't", why
        return ("returned unchanged" if why.startswith("unsolved") else "error raised"), why
    if a["kind"] == "value" and isinstance(a["value"], list) and a["value"][:2] == ["opaque", "undefined"]:
        return "says it can't", "says that the value is undefined"
    if a["kind"] == "value" and isinstance(a["value"], list) and a["value"][:2] == ["opaque", "no_limit"]:
        return "answered", "says that there is no limit"
    points = samples(problem, problem["symbols"])
    used = [reached(x, points) for x in trees(a)]
    parts = [x for e in used for x in unevaluated(e)]
    inside = {id(y) for x in parts if x[0] == "opaque" and x[1] in LEFT_UNDONE for y in walk(x) if y is not x}  # options and the like
    unread = sorted({x[1] for x in parts if x[0] == "opaque" and isinstance(x[1], str) and x[1] not in LEFT_UNDONE and id(x) not in inside})
    if unread:
        return "not supported yet", "can't read " + ", ".join(unread)
    if parts:
        whole = all(isinstance(e, list) and (e in parts or e[:2] == ["opaque", "guard"] and e[2] in parts) for e in used)
        return ("returned unchanged" if whole else "partly answered"), ""
    if a["kind"] == "value" and a["value"] == problem["problem"].get("of"):
        return "returned unchanged", ""
    if any(c.get("implicit") for c in a.get("cases", [])) and not any(c.get("solutions") for c in a["cases"]):
        return "partly answered", "a relation, not solved for the function"
    if a["kind"] == "solutions" and any(map(unsolved, a["cases"])) and not any(c.get(k) for c in a["cases"] for k in ("solutions", "families", "region")):
        return "partly answered", "only special cases are solved"
    return "answered", ""


def claims(raw):
    """What the system itself says about the answer."""
    if not raw["steps"]:
        return []
    a = raw["steps"][-1]
    out = list(a.get("claims", []))
    if any(conditional(x) for x in trees(a)) or any(c.get("condition") not in (None, ["const", "true"]) for c in a.get("cases", [])):
        out.append("conditional")
    if any(c.get("complete") is False for c in a.get("cases", [])):
        out.append("possibly not all")
    return out


def not_expanded(problem, answer):
    """Is this "series" the function itself? That is no wrong series, but a question given back."""
    of, seen = tree(problem["problem"]["of"]), 0
    for p in samples(problem, problem["symbols"])[:6]:
        try:
            if not same(value(answer, p), value(of, p), 1e-9):
                return False
            seen += 1
        except (Undefined, Unknown):
            pass
    return seen > 0


def report(problem, way, raw):
    state, why = outcome(raw, problem)
    check = way.get("check") or problem["check"]
    out = {"outcome": state}
    f, shape = found(), None
    none_right = check["method"] == "no_closed_form" and state in ("says it can't", "returned unchanged") or check["method"] == "no_limit" and ("does not exist" in why or "does not converge" in why)
    none_right = none_right or "does not converge" in why and check["method"] == "equals" and tree(check["value"]) in INFINITE
    if none_right:
        f = found("yes")
    elif problem["problem"]["operation"] == "series" and state == "answered" and raw["steps"][-1]["kind"] == "value" and not_expanded(problem, raw["steps"][-1]["value"]) and findings(problem, way, raw["steps"][-1])["correct"] != "yes":
        out["outcome"], f = "returned unchanged", found("undecided", correct_why="the function itself, not expanded")
    elif state == "answered" and raw["steps"][-1]["kind"] == "refused" and findings(problem, way, raw["steps"][-1])["correct"] == "no":
        out["outcome"], why = "says it can't", f"refuses: {raw['steps'][-1]['why']}"  # no answer, so it can't be a wrong one
    elif state == "answered" and raw["steps"][-1]["kind"] == "none":
        f = found("undecided" if check["method"] == "computed" else "no", correct_why=f"says: {why}")
    elif state in ("answered", "partly answered") or state == "returned unchanged" and raw["steps"][-1]["kind"] == "value" and not any(unevaluated(reached(x, samples(problem, problem["symbols"]))) for x in trees(raw["steps"][-1])):
        answer = raw["steps"][-1]
        f = findings(problem, way, answer)
        if name := f["notes"].get("left_standing"):  # the function is left as it is, and nothing can run it
            out["outcome"], why, f = "says it can't", f"leaves the function {name}, which doesn't exist there", found()
        shape = form(problem, way, answer, samples(problem, {**problem["symbols"], **way.get("symbols", {})}))
        if "asked" in way and (f["correct"] != "yes" or f["conditions"] == "dropped") and findings(problem, {**way, "check": way["asked"]}, answer)["correct"] == "yes":
            f = {**f, "as_asked": "yes"}
    notes = f.pop("notes")
    if why:
        notes["outcome_why"] = why[:300]
    out.update(f, form=shape, claims=claims(raw), notes=notes)
    return {"summary": summary(problem, way, out), **out}


def summary(problem, way, r):
    """The first line that fits:"""
    if r["outcome"] in ("time limit", "memory limit", "crashed", "error raised", "not offered", "not supported yet", "says it can't"):
        return "right" if r["correct"] == "yes" else r["outcome"]
    if r.get("as_asked") == "yes":
        return "as asked"
    if r["correct"] == "no":
        return "wrong"
    if r["outcome"] == "returned unchanged" and r["correct"] != "yes":
        return "returned unchanged"
    if r["outcome"] == "partly answered":
        return "partly answered"
    if r["notes"].get("correct_why", "").startswith("still contains"):  # a letter that was to be replaced
        return "partly answered"
    if (way.get("check") or problem["check"])["method"] == "agreement":
        return "not settled"
    if r["correct"] != "yes":
        return "not supported yet"  # by our checker
    if r["notes"].get("accuracy_why"):
        return "loses accuracy"
    if r["complete"] == "some missing":
        return "results missing"
    if r["conditions"] == "dropped":
        return "condition dropped"
    if (way.get("check") or problem["check"]).get("short_form") and r["form"]["size"] > 1.5 * r["form"]["smallest_known"] + 1:
        return "not simplified"
    return "right"

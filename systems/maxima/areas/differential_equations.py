"""Differential equations: ode2 for one equation of first or second order, with ic1, ic2, or bc2 for the values that are given, and
desolve for linear systems and higher orders, with atvalue for values at 0. In another style, contrib_ode takes the place of ode2.
ode2 wants the unknown function as a symbol y, and desolve as y(x). Other conditions: solve finds the constants from them."""
from adapter_parts import MANUAL, free, unsolved
from area_files import NotOffered
from expressions import walk


def order(e, functions):
    return max((x[3] for x in walk(e) if isinstance(x, list) and x[0] == "derivative" and isinstance(x[3], int) and x[1][:1] == ["call"] and x[1][1] in functions), default=0)


def bare(e, f, x):
    """y(x) as y. None if y stands at another place too."""
    if e == ["call", f, x]:
        return f
    if isinstance(e, list) and e[:2] == ["call", f]:
        raise NotOffered("equations with the unknown function at several places", f"{MANUAL}, ode2")
    return [e[0], *(bare(y, f, x) for y in e[1:])] if isinstance(e, list) and e[0] not in ("const", "decimal") else e


def quoted(job, e):
    """Derivatives of unknown functions stand as 'diff in an equation."""
    return job.w(e).replace("diff(", "'diff(")


def given_values(s):
    """[(order, place, value), ...], or None if a condition has another form"""
    found = [(k, at, v) for _, k, at, v in s.get("initial", [])]
    for c in s.get("conditions", ["list"])[1:]:
        left, value = c[1], c[2]
        if left[:1] == ["call"] and len(left) == 3:
            found.append((0, left[2], value))
        elif left[0] == "at" and left[1][0] == "derivative" and left[1][1][:1] == ["call"]:
            found.append((left[1][3], left[3], value))
        else:
            return None
    return None if any("call" in str(v) for _, _, v in found) else found


def solve_ode(job, s):
    functions, x = s["functions"], s["variable"]
    equations = s["equations"][1:]
    if "then_replace" in s:
        raise NotImplementedError("new values in a solution")
    highest = max(order(e, functions) for e in equations)
    if len(functions) > 1 or len(equations) > 1 or highest > 2:
        return system(job, s)
    f, v = functions[0], job.names.there
    y, t = v[f], v[x]
    equation = quoted(job, bare(equations[0], f, x))
    if job.style == "other":
        job.load("contrib_ode")
        found = f"contrib_ode({equation}, {y}, {t})"
    else:
        found = f"ode2({equation}, {y}, {t})"
    values = given_values(s)
    if values == []:
        return found
    if values is None:
        return constants(job, s, found, highest)
    at = {(k, str(p)): (p, val) for k, p, val in values}
    general = found if job.style != "other" else f"first({found})"
    if highest == 1 and len(at) == 1 and values[0][0] == 0:
        _, p, val = values[0]
        return f"ic1({general}, {t} = {job.w(p)}, {y} = {job.w(val)})"
    if highest == 2 and len(at) == 2:
        (k, p, a), (m, q, b) = sorted(values, key=lambda z: z[0])
        if (k, m) == (0, 1) and p == q:
            return f"ic2({general}, {t} = {job.w(p)}, {y} = {job.w(a)}, 'diff({y}, {t}) = {job.w(b)})"
        if (k, m) == (0, 0):
            return f"bc2({general}, {t} = {job.w(p)}, {y} = {job.w(a)}, {t} = {job.w(q)}, {y} = {job.w(b)})"
    return constants(job, s, found, highest)


def constants(job, s, found, highest):
    """The general solution, put into the conditions, and solve for its constants"""
    f, x = s["functions"][0], job.name(s)
    y = job.names.there[f]
    conditions = [job.w(c) for c in s.get("conditions", ["list"])[1:]]
    conditions += [f"at(diff({y}({x}), {x}, {k}), {x} = {job.w(at)}) = {job.w(v)}" if k else f"{y}({job.w(at)}) = {job.w(v)}" for _, k, at, v in s.get("initial", [])]
    general = found if job.style != "other" else f"first({found})"
    return f"block([y_1: rhs({general})], define({y}({x}), y_1), {y} = subst(first(solve([{', '.join(conditions)}], {'[%c]' if highest == 1 else '[%k1, %k2]'})), y_1))"


def system(job, s):
    functions, x = s["functions"], s["variable"]
    values, t, v = given_values(s), job.name(s), job.names.there
    if values is None:
        raise NotImplementedError("conditions other than values at a place, for desolve")
    if any(p != 0 for _, p, _ in values):
        raise NotImplementedError("values at other places than 0, for desolve")
    first = "".join(f"atvalue({f'{v[f]}({t})' if k == 0 else f"'diff({v[f]}({t}), {t}, {k})"}, {t} = 0, {job.w(val)}), " for f, k, _, val in named(s))
    call = f"desolve([{', '.join(quoted(job, e) for e in s['equations'][1:])}], [{', '.join(f'{v[f]}({t})' for f in functions)}])"
    return f"({first}{call})" if first else call


def named(s):
    """The given values with their functions"""
    out = [(f, k, at, v) for f, k, at, v in s.get("initial", [])]
    for c in s.get("conditions", ["list"])[1:]:
        left = c[1]
        out.append((left[1], 0, left[2], c[2]) if left[0] == "call" else (left[1][1][1], left[1][3], left[3], c[2]))
    return out


def solution(job, s, out):
    tree, x, shown = out["tree"], s["variable"], out["text"]
    if tree in ("false", ["MLIST"]) or isinstance(tree, str):
        return unsolved(shown)
    rows = tree[1:] if tree[0] == "MLIST" else [tree]
    functions, solutions, implicit = s["functions"], [], []
    together = {}
    for e in rows:
        if not (isinstance(e, list) and e[0] == "MEQUAL"):
            return unsolved(shown)
        left, right = job.reader.read(e[1]), job.reader.read(e[2])
        f = left if left in functions else left[1] if isinstance(left, list) and left[:1] == ["call"] and left[1] in functions else None
        clear = f and not free(right, functions) and not any(isinstance(z, list) and z[0] == "call" and z[1] in functions and z[2] == x or isinstance(z, list) and z[0] == "opaque" and z[1] in ("ilt", "laplace") for z in walk(right))
        if clear and len(functions) > 1:
            together[f] = start_constants(right, functions)
        elif clear:
            solutions.append({f: start_constants(right, functions)})
        elif len(functions) == 1 and functions[0] in [*free(left, functions), *free(right, functions)]:
            implicit.append(called(["eq", left, right], functions[0], x))
        else:
            return unsolved(shown)
    if len(functions) > 1:
        if set(together) != set(functions):
            return unsolved(shown)
        solutions = [together]
    return {"kind": "solutions", "cases": [{"solutions": solutions, **({"implicit": implicit} if implicit else {}), "complete": True}]}


def called(e, f, x):
    if e == f:
        return ["call", f, x]
    return [e[0], *(called(y, f, x) for y in e[1:])] if isinstance(e, list) and e[0] not in ("const", "decimal", "call") else e


def start_constants(e, functions):
    """desolve writes its constants as y(0) and as the derivative of y at 0."""
    if isinstance(e, list) and e[0] == "call" and e[1] in functions and e[2] == 0:
        return f"{e[1].upper()}0_"
    if isinstance(e, list) and e[0] == "at" and isinstance(e[1], list) and e[1][0] == "derivative":
        return f"{e[1][1][1].upper()}{e[1][3]}_"
    return [e[0], *(start_constants(y, functions) for y in e[1:])] if isinstance(e, list) and e[0] not in ("const", "decimal") else e


def absent(what):
    def refuse(job, s):
        raise NotOffered(what, f"{MANUAL}: chapter Differential Equations")
    return refuse


CALLS = {"solve_ode": solve_ode, "solve_pde": absent("solving partial differential equations"), "solve_eigenproblem": absent("eigenvalue problems of differential equations")}
ANSWERS = {"solve_ode": solution}

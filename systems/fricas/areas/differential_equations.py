"""Differential equations: solve, for linear equations and systems, and for equations of first order. With the values of the function and
its derivatives at one place, solve takes them too; for other conditions the constants come from the general solution."""
from adapter_parts import MANUAL, free, unsolved, value
from area_files import NotOffered
from expressions import walk


def order(e, functions):
    return max((x[3] for x in walk(e) if isinstance(x, list) and x[0] == "derivative" and isinstance(x[3], int) and x[1][:1] == ["call"] and x[1][1] in functions), default=0)


def given_values(s):
    """[(function, order, place, value), ...], or None if a condition has another form"""
    found = [(f, k, at, v) for f, k, at, v in s.get("initial", [])]
    for c in s.get("conditions", ["list"])[1:]:
        left = c[1]
        if left[:1] == ["call"] and len(left) == 3:
            found.append((left[1], 0, left[2], c[2]))
        elif left[0] == "at" and left[1][0] == "derivative" and left[1][1][:1] == ["call"]:
            found.append((left[1][1][1], left[1][3], left[3], c[2]))
        else:
            return None
    return None if any("call" in str(v) for *_, v in found) else found


def solve_ode(job, s):
    functions, x, there = s["functions"], job.name(s), job.names.there
    equations = s["equations"][1:]
    if "then_replace" in s:
        raise NotImplementedError("new values in a solution")
    values = given_values(s)
    if values is None:
        raise NotImplementedError("conditions other than values at a place")
    highest = max(order(e, functions) for e in equations)
    if len(functions) > 1:
        call = f"solve([{', '.join(job.w(e) for e in equations)}], [{', '.join(there[f] for f in functions)}], {x})"
        if values:
            if any(k for _, k, _, _ in values) or len(values) != len(functions):
                raise NotImplementedError("given derivatives for a system of differential equations")
            c = [f"zzc{k + 1}" for k in range(len(functions))]
            parts = ", ".join(" + ".join([f"zz1.particular.{i + 1}", *(f"{a}*zz1.basis.{k + 1}.{i + 1}" for k, a in enumerate(c))]) for i in range(len(functions)))
            conditions = ", ".join(f"eval(zz2.{functions.index(f) + 1}, {x} = {job.w(at)}) = {job.p(v)}" for f, _, at, v in values)
            return f"(zz1 := {call}; zz2 := [{parts}]; zz3 := solve([{conditions}], [{', '.join(c)}]); [[eval(v, zz4) for v in zz2] for zz4 in zz3])"
        return call, {"particular": "entries(R.particular)", "basis": "[entries(v) for v in R.basis]"}
    y, equation = there[functions[0]], job.w(equations[0])
    general = f"solve({equation}, {y}, {x})"
    if not values:
        return general, {"all": "R", "particular": "R.particular", "basis": "R.basis"}
    places = {str(at) for _, _, at, _ in values}
    if len(places) == 1 and sorted(k for _, k, _, _ in values) == list(range(highest)):
        given = ", ".join(job.w(v) for _, _, _, v in sorted(values, key=lambda z: z[1]))
        return f"solve({equation}, {y}, {x} = {job.w(values[0][2])}, [{given}])"
    c = [f"zzc{k + 1}" for k in range(highest)]
    sum_ = " + ".join(["zz1.particular", *(f"{a}*zz1.basis.{k + 1}" for k, a in enumerate(c))])
    conditions = ", ".join(f"eval({f'D(zz2, {x}, {k})' if k else 'zz2'}, {x} = {job.w(at)}) = {job.p(v)}" for _, k, at, v in values)
    return f"(zz1 := {general}; zz2 := {sum_}; zz3 := solve([{conditions}], [{', '.join(c)}]); [eval(zz2, zz4) for zz4 in zz3])"


def solution(job, s, out):
    functions, x = s["functions"], s["variable"]
    particular, basis, whole = (value(job, out, k) for k in ("particular", "basis", "all"))
    if particular is not None and basis is not None:
        constants = [job.names.constant(f"C{k + 1}") for k in range(len(basis) - 1)]
        if len(functions) > 1:
            found = {f: ["add", particular[i + 1], *(["multiply", c, v[i + 1]] for c, v in zip(constants, basis[1:]))] for i, f in enumerate(functions)}
        else:
            n = order(s["equations"][1], functions)
            if len(constants) < n:
                return unsolved(out["text"])
            found = {functions[0]: ["add", particular, *(["multiply", c, v] for c, v in zip(constants, basis[1:]))] if constants else particular}
        return {"kind": "solutions", "cases": [{"solutions": [found], "complete": True}]}
    if whole is None:
        return None
    if isinstance(whole, list) and whole[0] == "list":  # with constants from the given values: one for each solution for these
        return {"kind": "solutions", "cases": [{"solutions": [dict(zip(functions, x[1:])) if len(functions) > 1 else {functions[0]: x} for x in whole[1:]], "complete": True}]}
    if ["call", functions[0], x] in list(walk(whole)):  # h(x, y(x)), which is constant
        if any(isinstance(z, list) and z[0] == "integral" for z in walk(whole)):
            return unsolved(out["text"])
        return {"kind": "solutions", "cases": [{"solutions": [], "implicit": [["eq", whole, job.names.constant("C1")]], "complete": True}]}
    return {"kind": "solutions", "cases": [{"solutions": [{functions[0]: whole}], "complete": True}]}


def absent(what):
    def refuse(job, s):
        raise NotOffered(what, f"{MANUAL}ElementaryFunctionODESolver.html")
    return refuse


CALLS = {"solve_ode": solve_ode, "solve_pde": absent("solving partial differential equations"), "solve_eigenproblem": absent("eigenvalue problems of differential equations")}
ANSWERS = {"solve_ode": solution}

"""Differential equations. DSolve takes an eigenvalue problem as it stands, with the parameter as a letter, and answers with conditions."""
READ = {"AiryAi": lambda r, a: ["airy_ai", r(a[0])], "AiryBi": lambda r, a: ["airy_bi", r(a[0])]}


def eigenproblem(job, s):
    x, equations = job.names.there[s["variable"]], [job.w(e) for e in [*s["equations"][1:], *s["conditions"][1:]]]
    return f"DSolve[{{{', '.join(equations)}}}, {{{', '.join(f'{job.names.there[f]}[{x}]' for f in s['functions'])}}}, {x}]"


def parts(e):
    return [x for c in e[1:] for x in parts(c)] if isinstance(e, list) and e[0] == "And" else [e]


def family(job, s, value, condition):
    """A branch such as {C[1] Sin[n Pi x], n in Integers && n >= 1 && k == n^2 Pi^2} -> one family of solutions"""
    k, constants, eigenvalue, first = job.names.there[s["parameter"]], [], None, {}
    for c in parts(condition):  # the whole number is a letter of Mathematica's own
        if isinstance(c, list) and c[0] == "Element" and isinstance(c[1], str) and c[1] not in job.names.back:
            job.names.back[c[1]] = f"n{len(job.names.back)}"
    for c in parts(condition):
        if isinstance(c, list) and c[0] == "Equal" and k in c[1:]:
            eigenvalue = next(x for x in c[1:] if x != k)
        elif isinstance(c, list) and c[0] == "Element" and c[2] == "Integers":
            constants.append(job.reader.read(c[1]))
        elif isinstance(c, list) and c[0] in ("GreaterEqual", "Greater") and isinstance(c[2], int):
            first[str(job.reader.read(c[1]))] = c[2] + (c[0] == "Greater")
    if eigenvalue is None:
        return None
    return {"element": {s["parameter"]: job.reader.read(eigenvalue), s["functions"][0]: job.reader.read(value)},
            "parameters": {n: {1: "positive", 0: "natural"}.get(first.get(n), "integer") for n in constants}}


def eigenfamilies(job, s, out):
    tree, found = out["tree"], []
    unsolved = {"kind": "none", "why": f"unsolved: {out['text'][:200]}"}
    if not isinstance(tree, list) or tree[0] != "List":
        return unsolved
    for row in tree[1:]:
        value = row[1][2]
        if isinstance(value, list) and value[0] == "Piecewise":
            branches = [p[1:] for p in value[1][1:]]
        elif isinstance(value, list) and value[0] == "ConditionalExpression":
            branches = [value[1:]]
        else:
            return unsolved
        found += [family(job, s, *b) for b in branches]
    return {"kind": "solutions", "cases": [{"solutions": [], "families": found, "complete": True}]} if all(found) else unsolved


CALLS = {"solve_eigenproblem": eigenproblem}
ANSWERS = {"solve_eigenproblem": eigenfamilies}

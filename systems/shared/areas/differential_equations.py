"""Differential equations: those without a solution, and those with conditions that dsolve doesn't take, such as a given integral: the
general solution is put into the conditions, and they are solved for its constants."""
import sympy as S

import area_files


def conditions(system, step, results):
    if "conditions" not in step:
        try:
            return system.ode(step, results, lambda key: system.build(step[key], results))
        except ValueError as error:
            if "contradict" not in str(error):  # "Initial conditions contradict the solution" is an answer: there is no solution
                raise
            return [], {"kind": "solutions", "cases": [{"solutions": [], "complete": True}], "claims": [str(error)]}
    if len(step["functions"]) > 1:
        raise NotImplementedError("conditions for several functions")
    name, x = step["functions"][0], system.build(step["variable"], results)
    y = system.functions[name]
    general = S.dsolve(*system.build(step["equations"], results), y(x))
    answers = []
    for g in general if isinstance(general, list) else [general]:
        if g.lhs != y(x):
            return g, {"kind": "solutions", "cases": [{"solutions": [], "implicit": [system.read(g)], "complete": True}]}
        constants = sorted(g.rhs.free_symbols - set(system.symbols.values()), key=str)
        given = with_function(system, step["conditions"], name, S.Lambda(x, g.rhs), results)
        answers += [g.rhs.subs(row) for row in S.solve(given, constants, dict=True)]
    return answers, {"kind": "solutions", "cases": [{"solutions": [{name: system.read(a)} for a in answers], "complete": True}]}


def with_function(system, conditions, name, function, results):
    """The conditions with the solution in the place of the function."""
    kept = system.functions[name]
    system.functions[name] = function
    try:
        return system.build(conditions, results)
    finally:
        system.functions[name] = kept


def eigenproblem(system, step, results):
    raise area_files.NotOffered("eigenvalue problems: dsolve takes the parameter as given and doesn't look for its values", "https://docs.sympy.org/latest/modules/solvers/ode.html")


OPERATIONS = {"solve_ode": conditions, "solve_eigenproblem": eigenproblem}
READ = {"airyai": lambda system, x: ["airy_ai", system.read(x.args[0])], "airybi": lambda system, x: ["airy_bi", system.read(x.args[0])],
        "Heaviside": lambda system, x: ["heaviside", system.read(x.args[0])]}  # its second argument is only the value at 0

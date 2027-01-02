"""Differential equations with conditions beyond start values, and eigenvalue problems: everything goes into one call of solve."""


def conditions(system, step, results):
    if "conditions" not in step:
        return None
    everything = system.conjunction(system.build(step["equations"], results) + system.build(step["conditions"], results))
    return system.solutions(everything.solve(*(system.functions[f] for f in step["functions"])), step["functions"], step["variable"])


def eigenproblem(system, step, results):
    everything = system.conjunction(system.build(step["equations"], results) + system.build(step["conditions"], results))
    unknowns = [step["parameter"], *step["functions"]]
    return system.solutions(everything.solve(system.symbols[step["parameter"]], *(system.functions[f] for f in step["functions"])), unknowns, step["variable"])


OPERATIONS = {"solve_ode": conditions, "solve_eigenproblem": eigenproblem}

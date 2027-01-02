"""A general solution needs independent constants, not only enough letters."""
from check import findings
from expressions import parse


def faults():
    def complete(y, method, equation="y(x)"):
        problem = {"symbols": {"x": {"domain": "real"}}, "functions": ["y"], "assume": [], "check": {"method": method, "constants": 2, "linear": True},
                   "problem": {"operation": "solve_ode", "functions": ["y"], "variable": "x", "equations": ["list", parse(f"derivative(y(x), x, 2) = {equation}", ["y"])]}}
        answer = {"kind": "solutions", "cases": [{"solutions": [{"y": parse(y)}], "complete": True}]}
        f = findings(problem, {}, answer)
        return f["correct"], f["complete"]
    cases = [("C1*exp(x) + C2*exp(-x)", "y(x)", "every result"), ("C1*sinh(x + C2)", "y(x)", "every result"), ("C1*exp(x + C2)", "y(x)", "some missing"),
             ("C1*exp(x) + C2*exp(x)", "y(x)", "some missing"), ("(C1 + C2)*exp(-x)", "y(x)", "some missing"), ("C1 + C2*x", "0", "every result"), ("C1 + C2", "0", "some missing")]
    return [f"{method}: {y} counts as {got}, not {want}" for method in ("ode", "differential") for y, equation, want in cases
            if (got := complete(y, method, equation)) != ("yes", want)]

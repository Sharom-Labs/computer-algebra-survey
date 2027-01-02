"""Each kind of check for geometry accepts a right answer in an unusual form, and refuses a spoiled one."""
from check import findings
from expressions import parse

REAL, SPHERE = {"domain": "real"}, "[[1, 0], [0, sin(u)^2]]"
CASES = [  # method, further fields of the check, question, answer, (correct, complete or None)
    ("curvature", {}, {"operation": "curvature", "quantity": "ricci", "metric": SPHERE, "coordinates": "[u, v]"}, "[[1, 0], [0, 1 - cos(u)^2]]", ("yes", None)),
    ("curvature", {}, {"operation": "curvature", "quantity": "ricci", "metric": SPHERE, "coordinates": "[u, v]"}, "[[-1, 0], [0, -sin(u)^2]]", ("no", None)),
    ("curvature", {}, {"operation": "curvature", "quantity": "christoffel", "metric": SPHERE, "coordinates": "[u, v]"}, "[[[0, 0], [0, -sin(2*u)/2]], [[0, cot(u)], [cot(u), 0]]]", ("yes", None)),
    ("curvature", {}, {"operation": "curvature", "quantity": "kretschmann", "metric": SPHERE, "coordinates": "[u, v]"}, "4", ("yes", None)),
    ("vector_operation", {}, {"operation": "curl", "of": "[u*v, u]", "coordinates": "[u, v]"}, "1 - u", ("yes", None)),
    ("vector_operation", {}, {"operation": "curl", "of": "[u*v, u]", "coordinates": "[u, v]"}, "u - 1", ("no", None)),
    ("potential", {}, {"operation": "potential", "of": "[2*u*v, u^2]", "coordinates": "[u, v]"}, "u^2*v + C1", ("yes", None)),
    ("potential", {}, {"operation": "potential", "of": "[2*u*v, u^2]", "coordinates": "[u, v]"}, "u^2*v + u", ("no", None)),
    ("locus", {"equation": "u^2 - v^2"}, {"operation": "envelope", "coordinates": "[u, v]"}, "(u - v)*(u + v)^2 = 0", ("yes", "every result")),
    ("locus", {"equation": "u^2 - v^2"}, {"operation": "envelope", "coordinates": "[u, v]"}, "u = v", ("yes", "some missing")),
    ("locus", {"equation": "u^2 - v^2"}, {"operation": "envelope", "coordinates": "[u, v]"}, "(u^2 - v^2)*(u - 3) = 0", ("no", None)),
    ("parametrization", {"dimension": 1}, {"operation": "parametrize", "equations": "[u^2 + v^2 = 1]", "coordinates": "[u, v]"}, "[2*t/(1 + t^2), (1 - t^2)/(1 + t^2)]", ("yes", "every result")),
    ("parametrization", {"dimension": 1}, {"operation": "parametrize", "equations": "[u^2 + v^2 = 1]", "coordinates": "[u, v]"}, "[3/5, 4/5]", ("yes", "some missing")),
    ("accelerations", {}, {"operation": "accelerations", "of": "v^2*u/2 - u", "positions": "[u]", "velocities": "[v]"}, "[-(v^2/2 + 1)/u]", ("yes", None)),
    ("accelerations", {}, {"operation": "accelerations", "of": "v^2*u/2 - u", "positions": "[u]", "velocities": "[v]"}, "[(v^2/2 - 1)/u]", ("no", None)),
]


def faults():
    out = []
    for method, fields, goal, answer, (correct, complete) in CASES:
        goal = {k: parse(v) if v[:1] in "[" or k == "of" else v for k, v in goal.items()}
        problem = {"symbols": {"u": REAL, "v": REAL}, "functions": [], "assume": [], "check": {"method": method, **fields}, "problem": goal}
        f = findings(problem, {}, {"kind": "value", "value": parse(answer)})
        if f["correct"] != correct or complete and f["complete"] != complete:
            out.append(f"{method}: {answer} counts as {f}")
    return out

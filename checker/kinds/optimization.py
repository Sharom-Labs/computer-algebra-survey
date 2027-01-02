"""optimum: the answer is [value, [coordinates]], or [value, false] if the value is only approached. Fields: `value`, `reached`, `tolerance`."""
import mpmath as mp
from check import Excluded, answered, found, point_text, tree
from evaluate import real, same, value


def holds(c, env, slack=mp.mpf(10) ** -20):
    """A condition at a computed place, with room for rounding at the border."""
    if c[0] in ("and", "or"):
        return (all if c[0] == "and" else any)(holds(x, env) for x in c[1:])
    if c[0] in ("le", "ge"):
        x, y = (real(value(s, env)) for s in c[1:])
        return not isinstance(x, mp.mpc) and not isinstance(y, mp.mpc) and ((y - x if c[0] == "le" else x - y) >= -slack * (1 + abs(x) + abs(y)))
    return bool(value(c, env))


def _optimum(problem, check, goal, answer, points):
    """The answer is [value, [coordinates]], or [value, false] if the value isn't reached. `value` may contain parameters."""
    v, names = answer["value"], goal["variables"][1:]
    if not (isinstance(v, list) and v[0] == "list" and len(v) > 1):
        v = ["list", v]
    reached, want, good, left = check.get("reached", True), tree(check["value"]), 0, ""
    place = v[2] if len(v) > 2 else None
    for p in points or [{}]:
        p = {k: x for k, x in p.items() if k not in names}
        right = value(want, p)
        try:
            got = answered(lambda: value(v[1], p))
            if not same(got, right, mp.mpf(check.get("tolerance", 1e-12))):
                return found("no", correct_why=f"{mp.nstr(got, 10)}, but {mp.nstr(right, 10)} is right" + (f" at {point_text(p, p)}" if p else ""))
            if isinstance(place, list) and place[0] in ("list", "matrix"):
                if not reached:
                    return found("no", correct_why="the value is only approached, but the answer names a place for it")
                env = {**p, **{u: answered(lambda: value(x, p)) for u, x in zip(names, place[1:])}}
                if not all(holds(c, env) for c in goal.get("constraints", ["list"])[1:]):
                    return found("no", correct_why=f"the place {point_text(env, names)} breaks a condition")
                if any(problem["symbols"][u]["domain"] in ("integer", "natural") and env[u] != mp.nint(env[u]) or problem["symbols"][u]["domain"] != "complex" and isinstance(env[u], mp.mpc) for u in names):
                    return found("no", correct_why=f"the place {point_text(env, names)} isn't in the domain")
                there = value(goal["of"], env)
                if not same(there, right, 1e-12):
                    return found("no", correct_why=f"at {point_text(env, names)} the value is {mp.nstr(there, 10)}")
            elif place == ["const", "false"] and reached:
                return found("no", correct_why="says that the value isn't reached, but it is")
            good += 1
        except Excluded as error:
            left = left or f"leaves out {point_text(p, p)}: {error}"
    if not good:
        return found("undecided", conditions="needlessly narrow", correct_why=left)
    said = place is not None or mp.isinf(value(want, {k: x for k, x in (points or [{}])[0].items() if k not in names}))
    return found("yes", "every result" if said else "some missing", "needlessly narrow" if left else "none needed", complete_why="" if said else "where the value is reached, or that it isn't", conditions_why=left)


METHODS = {"optimum": _optimum}

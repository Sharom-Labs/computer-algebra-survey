"""Checks of answers that are matrices or vectors.

matrix         every entry equals that of `value`
kernel         vectors that the matrix sends to 0, independent, and as many as there can be
eigenvectors   [[eigenvalue, [vector, ...]], ...]
decomposition  `form`: jordan [P, J], qr [Q, R], lu [P, L, U] with P A = L U, cholesky L, diagonal [P, D]
"""
import mpmath as mp
from check import compare, conditional, found, point_text, special_points, tree
from evaluate import Undefined, Unknown, same, symbols, value
from expressions import show
from matrix_rank import rank


def branch(e, p):
    """The list that holds at a point, if the answer distinguishes cases."""
    if isinstance(e, list) and e[0] == "piecewise":
        pair = next((x for x in e[1:] if value(x[2], p)), None)
        if pair is None:
            raise Undefined("no branch")
        return branch(pair[1], p)
    if isinstance(e, list) and e[:2] == ["opaque", "guard"]:
        if not value(e[3], p):
            raise Undefined("outside the condition")
        return branch(e[2], p)
    return e


def grid(e):
    """Rows of trees; a list of numbers is one column."""
    if isinstance(e, list) and e[0] == "opaque" and e[1] == "guard":
        return [[["opaque", "guard", x, e[3]] for x in row] for row in grid(e[2])]
    if not isinstance(e, list) or e[0] not in ("matrix", "list"):
        raise Unknown(f"not a matrix: {show(e)[:80]}")
    return [row[1:] if isinstance(row, list) and row[0] == "list" else [row] for row in e[1:]]


def number(e, p):
    return mp.matrix([[value(x, p) for x in row] for row in grid(e)])


def near(a, b, tolerance=mp.mpf(10) ** -18):
    return a.rows == b.rows and a.cols == b.cols and mp.mnorm(a - b, 1) <= tolerance * (1 + mp.mnorm(a, 1) + mp.mnorm(b, 1))


def _matrix(problem, check, goal, answer, points):
    """Every entry equals that of `value`, or of the result computed from the definition (exponential and powers)."""
    got = grid(answer["value"])
    if "value" in check:
        want = grid(tree(check["value"]))
        right = lambda p: [[(lambda x=x: value(x, p)) for x in row] for row in want]
        shape = (len(want), len(want[0]))
    elif goal["operation"] == "matrix_exponential":
        right = lambda p: [[(lambda x=x: x) for x in row] for row in mp.expm(number(goal["of"], p)).tolist()]
        shape = (len(grid(goal["of"])),) * 2
    elif goal["operation"] == "matrix_power":
        right = lambda p: [[(lambda x=x: x) for x in row] for row in (number(goal["of"], p) ** int(value(goal["exponent"], p))).tolist()]
        shape = (len(grid(goal["of"])),) * 2
    else:
        raise Unknown(goal["operation"])
    if (len(got), len(got[0])) == shape[::-1] and 1 in shape and shape[0] != shape[1]:
        got = [list(c) for c in zip(*got)]  # a row for a column
    if (len(got), len(got[0])) != shape:
        return found("no", correct_why=f"{len(got)} by {len(got[0])} entries, not {shape[0]} by {shape[1]}")
    names = symbols(["list", *(x for row in got for x in row)]) | symbols(goal["of"]) if "of" in goal else set(problem["symbols"])

    def lines(p):
        want = right(p)
        return [(f"entry {i + 1}, {j + 1}" + (f" at {point_text(p, names)}" if p else ""), (lambda x=x: value(x, p)), want[i][j]) for i, row in enumerate(got) for j, x in enumerate(row)]
    points = points if names else [{}]
    return compare([x for p in points for x in lines(p)], [x for p, _ in special_points(check, points) for x in lines(p)], mp.mpf(10) ** -12, conditional(answer["value"]))


def _kernel(problem, check, goal, answer, points):
    """Vectors that the matrix sends to 0, independent, and as many as the kernel has dimensions. A matrix with no kernel has an empty list."""
    for p in points[:4] or [{}]:
        v = branch(answer["value"], p)
        vectors = [x[1:] if x[0] == "list" else [r[1] for r in x[1:]] for x in v[1:]]
        m = number(goal["of"], p)
        want = m.cols - rank(m)
        for x in vectors:
            if len(x) != m.cols:
                return found("no", "not known", correct_why=f"a vector with {len(x)} entries, not {m.cols}")
            if mp.mnorm(m * mp.matrix([value(t, p) for t in x]), 1) > 1e-20:
                return found("no", "not known", correct_why=f"{show(['list', *x])[:120]} is not sent to 0")
        have = rank(mp.matrix([[value(t, p) for t in x] for x in vectors])) if vectors else 0
        if have < len(vectors):
            return found("no", "not known", correct_why="the vectors depend on each other")
        if have < want:
            return found("yes" if have else "no", "some missing", correct_why="" if have else f"the kernel has dimension {want}", complete_why=f"only {have} of {want}")
    return found("yes", "every result", "none needed")


def _eigenvectors(problem, check, goal, answer, points):
    """A list of [eigenvalue, [vector, ...]]."""
    for p in points[:4] or [{}]:
        m, total = number(goal["of"], p), 0
        values = []
        for pair in branch(answer["value"], p)[1:]:
            l, vectors = value(pair[1], p), [mp.matrix([value(t, p) for t in x[1:]]) for x in pair[2][1:]]
            for x in vectors:
                if mp.mnorm(x, 1) < 1e-20 or mp.mnorm(m * x - l * x, 1) > 1e-18 * (1 + mp.mnorm(x, 1)):
                    return found("no", "not known", correct_why=f"{mp.nstr(x.T, 5)} is no eigenvector for {mp.nstr(l, 6)}")
            if rank(mp.matrix([list(x) for x in vectors])) < len(vectors):
                return found("no", "not known", correct_why=f"the vectors for {mp.nstr(l, 6)} depend on each other")
            if any(same(l, x, 1e-15) for x in values):
                raise Unknown("an eigenvalue twice")
            values.append(l)
            total += len(vectors)
        want, todo = 0, []
        with mp.workdps(60):
            for l in mp.eig(m, left=False, right=False):
                if not any(abs(l - x) < mp.mpf(10) ** -9 * (1 + abs(l)) for x in todo):
                    todo.append(l)
        for l in todo:
            want += m.rows - rank(m - l * mp.eye(m.rows), mp.mpf(10) ** -8)
        if total < want:
            return found("yes", "some missing", complete_why=f"only {total} of {want} independent eigenvectors")
    return found("yes", "every result", "none needed")


def _decomposition(problem, check, goal, answer, points):
    """`form`: jordan [P, J], qr [Q, R], lu [P, L, U] with P A = L U, cholesky L, diagonal [P, D]."""
    form = check["form"]
    parts = [answer["value"]] if form == "cholesky" else answer["value"][1:]
    if len(parts) != {"cholesky": 1, "lu": 3}.get(form, 2):
        return found("no", correct_why=f"{len(parts)} matrices")
    for p in points[:4] or [{}]:
        a, (x, *rest) = number(goal["of"], p), [number(m, p) for m in parts]
        zero = lambda m, where: all(abs(m[i, j]) < 1e-18 for i in range(m.rows) for j in range(m.cols) if where(i, j))
        if form in ("jordan", "diagonal"):
            j = rest[0]
            good = near(a * x, x * j) and rank(x) == a.rows
            shape = zero(j, lambda r, c: c not in (r, r + 1)) and all(abs(j[k, k + 1]) < 1e-18 or same(j[k, k + 1], 1) and same(j[k, k], j[k + 1, k + 1]) for k in range(j.rows - 1))
            shape = shape and (form == "jordan" or zero(j, lambda r, c: r != c))
        elif form == "qr":
            good, shape = near(a, x * rest[0]), near(x.H * x, mp.eye(x.cols)) and zero(rest[0], lambda r, c: r > c)
        elif form == "lu":
            good, shape = near(x * a, rest[0] * rest[1]), zero(rest[0], lambda r, c: r < c) and zero(rest[1], lambda r, c: r > c) and zero(x * x.T - mp.eye(x.rows), lambda r, c: True)
        else:
            good, shape = near(a, x * x.H), zero(x, lambda r, c: r < c) and all(mp.re(x[k, k]) > 0 for k in range(x.rows))
        if not good:
            return found("no", correct_why="the product isn't the given matrix" + (f" at {point_text(p, p)}" if p else ""))
        if not shape:
            return found("no", correct_why=f"the matrices don't have the shape that {form} asks for")
    return found("yes", "every result", "none needed" if not symbols(goal["of"]) else "not known")


METHODS = {"matrix": _matrix, "kernel": _kernel, "eigenvectors": _eigenvectors, "decomposition": _decomposition}

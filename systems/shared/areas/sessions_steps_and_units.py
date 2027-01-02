"""Several questions at once, large expressions, saved files, derivations, and units with SymPy's interface.

Several at once: threads and processes as Python's own library offers them. Sizes: each in a process of its own (session.py). Saving: the package's own file format, or pickle.
Steps: integral_steps, for antiderivatives only. Units: sympy.physics.units with convert_to.
"""
import json
import os
import pickle
import sys
import tempfile
import time
from pathlib import Path

import session
import sympy as S
from area_files import NotOffered
from described import described
from sized_steps import put

TOGETHER = 55  # seconds of processor time for all sizes of one problem together


def jobs(step):
    out = []
    for j in step["jobs"]:
        plain = {k: v for k, v in j.items() if k != "for"}
        out += [{k: put(v, "n", n) for k, v in plain.items()} for n in j["for"]] if "for" in j else [plain]
    return out


def modular(x, m):
    """A fraction modulo a prime."""
    x = S.nsimplify(x) if x.has(S.Float) else x
    p, q = S.fraction(S.together(x)) if not x.is_Rational else (x.p, x.q)
    return str(int(p) % m * pow(int(q), -1, m) % m)


def parallel(system, step, results):
    """Threads and processes as Python's own library offers them; sympy has no call of its own for it."""
    if step["how"] == "by itself" and "RAYON_NUM_THREADS" in os.environ:
        return None, session.alone(system, step)
    questions, started = jobs(step), (time.perf_counter(), sum(os.times()[:4]))
    rounds = []
    if step["how"] == "by itself":
        rounds = [[session.one(system, q) for q in questions]]
    else:
        from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
        if step["how"] == "threads":
            with ThreadPoolExecutor(step["workers"]) as pool:
                for _ in range(step["rounds"]):
                    rounds.append(list(pool.map(lambda q: session.one(system, q), questions)))
        else:
            with ProcessPoolExecutor(step["workers"]) as pool:
                for _ in range(step["rounds"]):
                    rounds.append(list(pool.map(session.in_process, [(os.path.abspath(sys.argv[0]), session.letters(system), q) for q in questions])))
    wall, processor = time.perf_counter() - started[0], sum(os.times()[:4]) - started[1]
    return None, {"kind": "parallel", "how": step["how"], "workers": step["workers"], "ended": False, "answers": rounds if len(rounds) > 1 else rounds[0],
                  "several_cores": "not measured" if wall < 0.5 else "yes" if processor > 1.5 * wall else "no"}


def make(system, build, n):
    """The expression of size n."""
    term = lambda text, k: system.build(put(text, "k", k), {})
    if "sum" in build:
        return S.Add(*[term(build["sum"], k) for k in range(1, n + 1)])
    if "fold" in build:
        e, f = system.build(build["start"], {}), put(build["fold"], "z", ["ref", "z"])
        for k in range(1, n + 1):
            e = system.build(put(f, "k", k), {"z": e})
        return e
    if "nest" in build:
        e, f = system.build(build["start"], {}), put(build["nest"], "z", ["ref", "z"])
        for _ in range(n):
            e = system.build(f, {"z": e})
        return e
    if "matrix" in build:
        return S.Matrix(n, n, lambda i, j: system.build(put(put(build["matrix"], "p", int(i) + 1), "q", int(j) + 1), {}))
    if "text" in build:
        from expressions import show
        line = show(build["text"]).replace("^", "**").replace("·", "*")
        return S.parse_expr(" + ".join(line.replace("k", str(k)) for k in range(1, n + 1)), local_dict=system.symbols)
    if "letters" in build:
        return S.Add(*[k * v for k, v in enumerate(S.symbols(f"v1:{n + 1}"), 1)])
    return system.build(put(build["of"], "n", n), {})


def grown(system, step, n):
    e, then, probe = make(system, step["build"], n), step.get("then"), step["probe"]
    if then:
        op = then["operation"]
        if op == "coefficient":
            e = S.Poly(e, *(system.symbols[v] for v in then["powers"])).coeff_monomial(S.Mul(*(system.symbols[v] ** k for v, k in then["powers"].items())))
        elif op == "matrix_power":
            e = e ** then["power"]
        else:
            e = system.run({**then, "of": ["ref", "grown"]}, {"grown": e})[0]
    if probe["kind"] == "terms":
        return str(len(S.Add.make_args(e)))
    if probe["kind"] == "digits":
        i, j = probe["entry"]
        return str(S.N(e[i - 1, j - 1], probe["digits"]))
    if "at" in probe:
        # the check, not the question: numbers go straight into the place of the letters, as with Mathematica's /.
        e = e.xreplace(dict.fromkeys(e.free_symbols, S.Integer(probe["at"]["*"])) if "*" in probe["at"] else {system.symbols[v]: S.sympify(x) for v, x in probe["at"].items()})
    return modular(S.sympify(e), probe["modulo"])


def grow(system, step, results):
    if "size" in step:  # inside the process for one size
        return None, grown(system, step, step["size"])
    return None, session.grow(system, step, TOGETHER)


def file_format():
    """The package's own file format, where it has one. Otherwise pickle, which the documentation of Python calls unsafe for files from others."""
    package = sys.modules[type(S.Integer(1)).__module__.split(".")[0]]
    if hasattr(package, "to_bytes"):
        return "to_bytes", package.to_bytes, package.from_bytes
    return "pickle", pickle.dumps, pickle.loads


def save(system, step, results):
    e = system.run(step["first"], {})[0] if "first" in step else make(system, step["grow"]["build"], step["grow"]["size"]) if "grow" in step else system.build(step["of"], {})
    with tempfile.TemporaryDirectory() as folder:
        file, mark = Path(folder) / "saved", Path(folder) / "mark"
        name, dumps, _ = file_format()
        data = dumps(e)
        if step.get("damaged") == "cut":
            data = data[:len(data) // 2]
        elif step.get("damaged") == "changed":
            data = data.replace(b"\x07", b"\x05", 1) if b"\x07" in data else bytes([*data[:len(data) // 2], data[len(data) // 2] ^ 1, *data[len(data) // 2 + 1:]])
        elif step.get("runs_code"):
            data = b"cos\nsystem\n(S'touch " + str(mark).encode() + b"'\ntR."
        file.write_bytes(data)
        child = session.start({"open": str(file), "then": step["then"], **session.letters(system)})
        line = session.reader(child).get()
        session.stop(child)
        got = line["opened"] if line else {"error": f"the new process ended with exit {child.returncode}", "after": None, "then": []}
        return None, {"kind": "saved", "format": name, "before": system.read(e) if not isinstance(e, (list, tuple)) else ["list", *map(system.read, e)], "ran_code": mark.exists() if step.get("runs_code") else None, "says_safe": False, **got}


def opened(system, job):
    try:
        e = file_format()[2](Path(job["open"]).read_bytes())
        after = ["list", *map(system.read, e)] if isinstance(e, (list, tuple)) else system.read(e)
    except Exception as error:
        return {"error": f"{type(error).__name__}: {error}"[:200], "after": None, "then": []}
    answers = []
    for s in job["then"]:
        if s["operation"] == "compute" and isinstance(e, (list, tuple)):
            answers.append({"kind": "value", "value": after})
            continue
        try:
            answers.append(system.run(s, {"saved": e})[1])
        except Exception as error:
            answers.append({"kind": "none", "why": f"{type(error).__name__}: {error}"[:200]})
    return {"error": None, "after": after, "then": answers}


def show_steps(system, step, results):
    """integral_steps, for antiderivatives only."""
    task = step["task"]
    if task["operation"] != "integrate":
        raise NotImplementedError("steps of anything but antiderivatives")
    from sympy.integrals.manualintegrate import integral_steps
    rule = integral_steps(system.build(task["of"], {}), system.symbols[task["variable"]])
    claims = []

    def go(r, where):
        inner = where
        if hasattr(r, "u_func"):
            system.symbols[r.u_var.name] = r.u_var
            inner = {**where, r.u_var.name: system.read(r.u_func)}
        for part in [v for v in vars(r).values() if hasattr(v, "integrand")] + [x for v in vars(r).values() if isinstance(v, (list, tuple)) for x in v if hasattr(x, "integrand")]:
            go(part, inner)
        v = r.variable.name
        claims.append({"says": ["eq", ["integral", system.read(r.integrand), v], system.read(r.eval())], "where": where} if where else {"says": ["eq", ["integral", system.read(r.integrand), v], system.read(r.eval())]})
    go(rule, {})
    if "from" not in task and "integral" in json.dumps(claims[-1]["says"][2]):
        return rule, {"kind": "none", "why": "unsolved: no rule for a part of it"}
    return rule, {"kind": "steps", "claims": claims, "answer": system.run(task, {})[1] if "from" in task else {"kind": "value", "value": claims[-1]["says"][2]}}


def calculate_units(system, step, results):
    """sympy.physics.units with convert_to."""
    import sympy.physics.units as U
    prefixes = {"kilo": 3, "mega": 6, "giga": 9, "centi": -2, "milli": -3, "micro": -6, "nano": -9, "pico": -12}

    def unit(e):
        if isinstance(e, str):
            if e in ("one", "radian"):
                return S.Integer(1) if e == "one" else U.radian
            if hasattr(U, e):
                return getattr(U, e)
            for p, n in prefixes.items():
                if e.startswith(p) and hasattr(U, e[len(p):]):
                    return S.Integer(10) ** n * getattr(U, e[len(p):])
            raise NotOffered(f"the unit {e}", "no such name in sympy.physics.units")
        if isinstance(e, int):
            return S.Integer(e)
        a = [unit(x) if k == 0 or e[0] != "power" else system.build(x, {}) for k, x in enumerate(e[1:])]
        return {"multiply": lambda: S.Mul(*a), "divide": lambda: a[0] / a[1], "power": lambda: a[0] ** a[1]}[e[0]]()

    def go(e):
        if isinstance(e, list) and e[0] == "quantity":
            return system.build(e[1], {}) * unit(e[2])
        if isinstance(e, list) and e[0] not in ("const", "decimal"):
            return system.build([e[0], *(["ref", str(k)] for k in range(len(e) - 1))], {str(k): go(x) for k, x in enumerate(e[1:])})
        return system.build(e, {})
    e = go(step["of"])
    if "in" not in step:
        return e, {"kind": "left", "text": str(e)}
    target = unit(step["in"])
    parts = [q for q in S.sympify(target).atoms(U.Quantity)]
    r = U.convert_to(e, parts) if parts else U.convert_to(e, [U.meter, U.kilogram, U.second, U.ampere, U.kelvin])
    left = S.simplify(r / target)
    if left.atoms(U.Quantity):
        return r, {"kind": "left", "text": str(r)}
    return r, {"kind": "quantity", "value": system.read(left), "unit": step["in"]}


def shown(operation):
    def call(system, step, results):
        raw, answer = operation(system, step, results)
        return raw, described(answer)
    return call


def grow_or_size(system, step, results):
    return grow(system, step, results) if "size" in step else shown(grow)(system, step, results)


OPERATIONS = {"grow": grow_or_size, "open_saved": lambda system, step, results: (None, opened(system, step)), **{f.__name__: shown(f) for f in (parallel, save, show_steps, calculate_units)}}

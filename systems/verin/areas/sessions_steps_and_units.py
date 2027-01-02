"""Several questions at once, large expressions, saved files, and units with Verin.

Several at once: Python's threads and processes. Saving: verin.save and verin.load. Units: verin.units with convert_units. Steps: not offered.
"""
import os
import re
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path

import session
import verin as V
from area_files import NotOffered
from described import described
from sized_steps import put
from verin import units as U

TOGETHER = 55  # seconds of processor time for all sizes of one problem together
SI = {"meter": "m", "second": "s", "gram": "g", "ampere": "A", "kelvin": "K", "minute": "min", "hour": "h", "liter": "L", "newton": "N", "joule": "J", "watt": "W", "pascal": "Pa", "volt": "V", "coulomb": "C", "hertz": "Hz",
      "electronvolt": "eV", "radian": "rad"}
PREFIXES = {"kilo": "k", "mega": "M", "giga": "G", "centi": "c", "milli": "m", "micro": "μ", "nano": "n", "pico": "p"}


def jobs(step):
    out = []
    for j in step["jobs"]:
        plain = {k: v for k, v in j.items() if k != "for"}
        out += [{k: put(v, "n", n) for k, v in plain.items()} for n in j["for"]] if "for" in j else [plain]
    return out


def parallel(system, step, results):
    if step["how"] == "by itself" and "RAYON_NUM_THREADS" in os.environ:
        return None, session.alone(system, step)
    questions, started, rounds = jobs(step), (time.perf_counter(), sum(os.times()[:4])), []
    if step["how"] == "by itself":
        rounds = [[session.one(system, q) for q in questions]]
    elif step["how"] == "threads":
        with ThreadPoolExecutor(step["workers"]) as pool:
            rounds = [list(pool.map(lambda q: session.one(system, q), questions)) for _ in range(step["rounds"])]
    else:
        with ProcessPoolExecutor(step["workers"]) as pool:
            rounds = [list(pool.map(session.in_process, [(os.path.abspath(sys.argv[0]), session.letters(system), q) for q in questions])) for _ in range(step["rounds"])]
    wall, processor = time.perf_counter() - started[0], sum(os.times()[:4]) - started[1]
    return None, {"kind": "parallel", "how": step["how"], "workers": step["workers"], "ended": False, "answers": rounds if len(rounds) > 1 else rounds[0],
                  "several_cores": "not measured" if wall < 0.5 else "yes" if processor > 1.5 * wall else "no"}


def make(system, build, n):
    """The expression of size n."""
    def total(terms):
        """In halves, because Verin has no call for a sum of a list."""
        while len(terms) > 1:
            terms = [terms[i] + terms[i + 1] if i + 1 < len(terms) else terms[i] for i in range(0, len(terms), 2)]
        return terms[0]
    if "sum" in build:
        return total([system.build(put(build["sum"], "k", k), {}) for k in range(1, n + 1)])
    if "fold" in build or "nest" in build:
        e, f = system.build(build["start"], {}), put(build.get("fold") or build["nest"], "z", ["ref", "z"])
        for k in range(1, n + 1):
            e = system.build(put(f, "k", k) if "fold" in build else f, {"z": e})
        return e
    if "matrix" in build:
        return V.Matrix([[system.build(put(put(build["matrix"], "p", i), "q", j), {}) for j in range(1, n + 1)] for i in range(1, n + 1)])
    if "text" in build:
        raise NotImplementedError("reading one long line")
    if "letters" in build:
        system.many = [V.Symbol(f"v{k}") for k in range(1, n + 1)]
        return total([k * v for k, v in enumerate(system.many, 1)])
    return system.build(put(build["of"], "n", n), {})


def grown(system, step, n):
    e, then, probe = make(system, step["build"], n), step.get("then"), step["probe"]
    if then:
        op = then["operation"]
        if op == "coefficient":
            raise NotImplementedError("the coefficient of a product of several symbols")
        e = e.matrix_power(then["power"]) if op == "matrix_power" else system.run({**then, "of": ["ref", "grown"]}, {"grown": e})[0]
    if probe["kind"] == "terms":
        return str(len(str(e).replace(" - ", " + ").split(" + ")))
    if probe["kind"] == "digits":
        i, j = probe["entry"]
        found = e.entry(i - 1, j - 1).numeric(digits=probe["digits"])  # rows and columns count from 0
        low, high = (Fraction(x) for x in re.fullmatch(r"Interval\((-?[\d/]+), (-?[\d/]+), .*", str(found.enclosure)).groups())
        with localcontext() as c:
            c.prec = probe["digits"]
            middle = (low + high) / 2
            return str(Decimal(middle.numerator) / Decimal(middle.denominator))
    if "at" in probe:
        e = e.substitute({v: probe["at"]["*"] for v in system.many} if "*" in probe["at"] else {system.symbols[v]: x for v, x in probe["at"].items()})
    value, m = system.finish(e), probe["modulo"]
    top, _, bottom = str(value).partition("/")
    return str(int(top) * pow(int(bottom or 1), -1, m) % m)


def grow(system, step, results):
    if "size" in step:  # inside the process for one size
        return None, grown(system, step, step["size"])
    return None, described(session.grow(system, step, TOGETHER))


def save(system, step, results):
    e = system.run(step["first"], {})[0] if "first" in step else make(system, step["grow"]["build"], step["grow"]["size"]) if "grow" in step else system.build(step["of"], {})
    show = lambda x: ["list", *(system.read(str(system.finish(v))) for v in x)] if isinstance(x, list) else system.read(str(system.finish(x)))
    with tempfile.TemporaryDirectory() as folder:
        file, mark = Path(folder) / "work.verin", Path(folder) / "mark"
        V.save(file, include_cache=False, saved=e)
        data = file.read_bytes()
        if step.get("runs_code"):  # its own files hold no code, so this is a file of Python's pickle that does
            file.write_bytes(b"cos\nsystem\n(S'touch " + str(mark).encode() + b"'\ntR.")
        if step.get("damaged"):
            half = len(data) // 2
            file.write_bytes(data[:half] if step["damaged"] == "cut" else bytes([*data[:half], data[half] ^ 1, *data[half + 1:]]))
        child = session.start({"open": str(file), "then": step["then"], **session.letters(system)})
        line = session.reader(child).get()
        session.stop(child)
        ran = mark.exists() if step.get("runs_code") else None
    got = line["opened"] if line else {"error": f"the new process ended with exit {child.returncode}", "after": None, "then": []}
    return None, described({"kind": "saved", "format": "verin.save", "before": show(e), "ran_code": ran, "says_safe": False, **got})


def open_saved(system, job, results):
    try:
        e = V.load(job["open"], merge=True)["saved"]  # into the workspace of the letters that the next steps use
        after = ["list", *(system.read(str(system.finish(v))) for v in e)] if isinstance(e, list) else system.read(str(system.finish(e)))
    except V.VerinError as error:
        return None, {"error": f"{type(error).__name__}: {error}"[:200], "after": None, "then": []}
    return None, {"error": None, "after": after, "then": [{"kind": "value", "value": after} if s["operation"] == "compute" and isinstance(e, list) else session.one(system, s, {"saved": e}) for s in job["then"]]}


def unit(e, system):
    if isinstance(e, int):
        return V.Integer(e)
    if isinstance(e, list):
        v = [unit(x, system) if e[0] != "power" or k == 0 else system.build(x, {}) for k, x in enumerate(e[1:])]
        if e[0] == "multiply":
            r = v[0]
            for x in v[1:]:
                r = r * x
            return r
        return v[0] / v[1] if e[0] == "divide" else v[0] ** v[1]
    if e == "one":
        return V.Integer(1)
    if e == "kilogram":
        return U.si.kg
    if e in ("foot", "inch"):
        return getattr(U.imperial, e)
    name = SI.get(e) or next((PREFIXES[p] + SI[e[len(p):]] for p in PREFIXES if e.startswith(p) and e[len(p):] in SI), None)
    if name is None or not hasattr(U.si, name):
        raise NotOffered(f"the unit {e}", "no such name in verin.units at this commit")
    return getattr(U.si, name)


SCALES = {"degree_celsius": "celsius", "degree_fahrenheit": "fahrenheit"}


def calculate_units(system, step, results):
    def go(e):
        if isinstance(e, list) and e[0] == "quantity":
            value = system.build(e[1], {})
            if isinstance(e[2], str) and e[2].startswith("degree_"):
                scale = getattr(U.temperature, SCALES[e[2].removesuffix("_difference")])
                return scale.difference(value) if e[2].endswith("_difference") else scale.at(value)
            return value * unit(e[2], system)
        if isinstance(e, list) and e[0] not in ("const", "decimal"):
            return system.build([e[0], *(["ref", str(k)] for k in range(len(e) - 1))], {str(k): go(x) for k, x in enumerate(e[1:])})
        return system.build(e, {})
    try:
        e = go(step["of"]).evaluate()
        if "in" not in step:
            return e, described({"kind": "left", "text": str(e)})
        scale = step["in"] if isinstance(step["in"], str) and step["in"].startswith("degree_") else None
        if scale:  # kelvin over the size of one degree, from the zero of the scale
            of = getattr(U.temperature, SCALES[scale.removesuffix("_difference")])
            kelvin = lambda q: (q / U.si.K).evaluate()
            zero, one = kelvin(of.at(V.Integer(0))), kelvin(of.at(V.Integer(1)))
            ratio = ((kelvin(e) if scale.endswith("_difference") else kelvin(e) - zero) / (one - zero)).evaluate()
            return e, described({"kind": "quantity", "value": system.read(str(ratio)), "unit": step["in"]})
        target = unit(step["in"], system)
        ratio = (e.convert_units(target) / target).evaluate() if step["in"] != "one" else e
    except (V.InvalidArgument, V.MathematicalError) as error:
        return None, described({"kind": "refused", "why": str(error)[:200]})
    if "[" in str(ratio):
        return e, described({"kind": "left", "text": str(e)})
    return e, described({"kind": "quantity", "value": system.read(str(ratio)), "unit": step["in"]})


def show_steps(system, step, results):
    raise NotOffered("steps of a derivation", "`recording.trace` lists the engine's calls, with one step from the question to the answer")


OPERATIONS = {"parallel": lambda *a: (None, described(parallel(*a)[1])), "grow": grow, "save": save, "open_saved": open_saved, "calculate_units": calculate_units, "show_steps": show_steps}

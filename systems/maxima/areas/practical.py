"""Practical features: digits, compiled functions, generated code, plots, interrupts, large expressions, saved files, and units.

Digits: bfloat with fpprec. Functions: compile, with mode_declare, and float around the value. C: gentran. Fortran: the package f90, and
gentran in the other style. Plots: the points in the file that plot2d writes for gnuplot, which doesn't have to be there. Interrupt:
Ctrl-C at Maxima's prompt. Saving: save, and load in a new session. Units: the packages ezunits and physical_constants.
"""
import json
import os
import re
import signal
import sys
import time

import processes
from adapter_parts import MANUAL, free
from area_files import NotOffered
from code_sandbox import run_code
from described import described
from session import AFTER, AT_ONCE, SECONDS, level
from sized_steps import put, sized

sys.set_int_max_str_digits(0)
MAIN = sys.modules["__main__"]  # the adapter
TOGETHER = 55  # seconds of processor time for all sizes of one problem together
MEGABYTES = 3300
UNITS = {"degree_celsius": "degC", "degree_fahrenheit": "degF", "foot": "feet", "gigapascal": "GPa", "picometer": "pm", "kilohertz": "kHz", "gigahertz": "GHz", "centimeter": "cm", "microsecond": "microsecond", "nanosecond": "ns"}
KNOWN = set("meter second kilogram gram ampere kelvin feet inch mile hour minute liter newton joule watt pascal volt coulomb hertz kilometer microsecond degC degF GPa pm kHz GHz cm ns".split())  # known_units()
CONSTANTS = {"speed_of_light": "%c", "elementary_charge": "%%e", "boltzmann_constant": "%%k"}


def nothing(out):
    return {"kind": "none", "why": MAIN.Job.trouble(out["said"]) if "tree" not in out else f"no answer: {out['text'][:150]}"}


def texts(tree):
    return [x[1] if isinstance(x, list) and x[0] == "String" else None for x in tree[1:]]


# ---------------------------------------------------------------- digits

def evaluate(job, s):
    return f"makelist(block([fpprec: n_1], string(bfloat({job.w(s['of'])}))), n_1, {s['digits']})"


def evaluated(job, s, out):
    results = []
    for n, t in zip(s["digits"], texts(out["tree"])):
        t = (t or "").replace("b", "e")
        results.append({"asked": n, "text": t} if re.fullmatch(r"-?\d*\.?\d+(e-?\d+)?|-?\d+\.(e-?\d+)?", t) else {"asked": n, "why": f"not a number: {t[:100]}"})
    return described({"kind": "digits", "results": results})


# ---------------------------------------------------------------- numbers

def compile_function(job, s):
    names = [job.names.there[v] for v in s["variables"]]
    points = [", ".join(repr(float(c)) for c in p) for p in s["points"]]
    columns = ", ".join("[" + ", ".join(repr(float(c)) for c in column) + "]" for column in zip(*s["points"]))
    one = ", ".join(f"errcatch(float(f_1({p})))" for p in points)
    given = ', '.join(names)  # with define, a derivative in the formula is taken once, before, and not at each number
    return f"(define(f_1({given}), buildq([b_1: {job.w(s['of'])}], (mode_declare([{given}], float), b_1))), compile(f_1), [[{one}], errcatch(float(f_1({columns})))])"


def number(job, tree):
    """As a double, nan, inf, or "error: ..." """
    if isinstance(tree, int):
        return repr(float(tree)) if abs(tree) < 10**308 else "inf"
    if isinstance(tree, list) and tree[0] == "Real":
        t = tree[1].lower().replace("d", "e")
        return "nan" if "nan" in t else ("-inf" if t.startswith("-") else "inf") if "inf" in t else t
    from evaluate import value
    try:
        z = complex(value(job.reader.read(tree), {}))
        return f"{z.real!r},{z.imag!r}"
    except Exception:
        return f"error: not a number: {json.dumps(tree)[:60]}"


def compiled(job, s, out):
    one, several = out["tree"][1], out["tree"][2]
    scalar = [number(job, x[1]) if len(x) > 1 else "error: an error instead of a number" for x in one[1:]]
    array = several[1][1:] if len(several) > 1 and isinstance(several[1], list) and several[1][0] == "MLIST" and len(several[1]) == len(s["points"]) + 1 else None
    return described({"kind": "numbers", "scalar": scalar, **({"array": [number(job, x) for x in array], "shape": [len(array)]} if array else {"array": None, "shape": [], "why": "the compiled function takes no lists"})})


def generate_code(job, s):
    """Names of our own, because Fortran doesn't tell x from X. %pi has no name in these languages."""
    if s["language"] not in ("C", "Fortran"):
        raise NotOffered(f"code in {s['language']}", f"{MANUAL}: fortran, f90, and gentran for Fortran, C, and Ratfor")
    e = job.w(s["of"])
    e = f"subst(%pi = float(%pi), {e})" if "%pi" in e else e
    cases = isinstance(s["of"], list) and s["of"][0] == "piecewise"  # f90 is for expressions only, gentran knows if
    if s["language"] == "Fortran" and not cases and job.style != "other":
        job.load("f90")
        return f"apply(f90, [result = {e}])"
    job.load("gentran")
    language = {"C": "c", "Fortran": "fortran"}[s["language"]]
    if cases:
        text = ""
        for p in reversed(s["of"][1:]):
            then = f"result: {job.w(p[1])}"
            text = then if p[2] == ["const", "true"] else f"if {job.w(p[2])} then {then}{f' else {text}' if text else ''}"
        return f"(gentranlang: {language}, gentran({text}))"
    return f"(gentranlang: {language}, apply(gentran, [subst(x_1 = {e}, '(result: x_1))]))"


def generated(job, s, out):
    lines = [x for x in out["said"] if not x.startswith("warning")]
    code = "\n".join(lines)
    if "result" not in code:
        return nothing({**out, "text": code or out["text"]})
    if s["language"] == "Fortran":  # the old fixed form marks the next line with a sign in column 6, and f90 with & at the end
        code = re.sub(r"(?<!&)\n\s*[.&]\s*", " &\n", code)
    back = {v: k for k, v in job.names.there.items()}
    code = re.sub(r"\b[A-Za-z]\w*\b", lambda m: back.get(m[0], m[0]), code)
    ran = code if s["language"] == "C" else re.sub(r"\bresult\b", "survey_f" if "f" in map(str.lower, s["variables"]) else "f", code)  # the name of our function there
    if isinstance(s["of"], list) and s["of"][0] == "piecewise":  # so that a place without a value is seen: result isn't set there
        name = re.search(r"\b(survey_f|f|result)\b(?==)", ran)[0]
        ran = (f"{name}=NAN;\n" if s["language"] == "C" else f"{name}=0\n{name}={name}/{name}\n") + ran
    return described({"kind": "code", "language": s["language"], "code": code, "ran": run_code(s["language"], ran, s["variables"], s["points"], "statements")})


# ---------------------------------------------------------------- plots

def plot(job, s):
    return f"plot2d({job.w(s['of'])}, [{job.name(s)}, {job.w(s['from'])}, {job.w(s['to'])}], [gnuplot_script_file, \"plot.gnuplot\"])"


def plotted(job, s, out):
    """The numbers after the command plot; an empty line or NaN ends a line of the picture."""
    from pathlib import Path
    found = out["tree"][1][1] if isinstance(out["tree"], list) and out["tree"][0] == "MLIST" and len(out["tree"]) > 1 else None
    found = found and f"{found}.kept"  # see Job.script
    if not found or not Path(found).exists():
        return nothing(out)
    text = Path(found).read_text().split("\nplot ", 1)[1].split("\n", 1)[1]
    lines = [[]]
    for row in text.splitlines():
        numbers = row.split()
        if len(numbers) == 2 and all(re.fullmatch(r"[-+]?[\d.]+([eE][-+]?\d+)?", x) for x in numbers):
            lines[-1].append([float(f"{float(x):.12g}") for x in numbers])
        elif lines[-1]:
            lines.append([])
    return described({"kind": "plot", "lines": [x for x in lines if len(x) > 1], "points": [x[0] for x in lines if len(x) == 1]})


# ---------------------------------------------------------------- a conversation

class Talk:
    """Maxima at its prompt"""

    def __init__(self, job, folder, limit):
        import queue
        import threading
        self.job, self.child, self.lines, self.said = job, MAIN.kernel(folder, limit), queue.Queue(), []

        def read():
            for x in MAIN.read(self.child):
                self.lines.put(x)
            self.lines.put(None)
        threading.Thread(target=read, daemon=True).start()

    def say(self, text):
        self.child.stdin.write(text + "$\n")
        self.child.stdin.flush()

    def used(self):
        now = processes.one(self.child.pid) if self.child.poll() is None else None
        return now and now[0]

    def megabytes(self):
        now = processes.one(self.child.pid) if self.child.poll() is None else None
        return now[1] >> 20 if now else 0

    def until(self, key, seconds=None):
        """The next line of ours with this key; "late" after so many seconds of processor time; None at the end"""
        begin = self.used() or 0
        while True:
            if self.lines.empty():
                if self.child.poll() is not None and self.lines.empty():
                    time.sleep(0.2)
                    if self.lines.empty():
                        return None
                elif seconds and (self.used() or 0) - begin > seconds:
                    return "late"
                time.sleep(0.05)
                continue
            x = self.lines.get()
            if x is None:
                return None
            if x[0] is None:
                self.said.append(x[1])
            elif key in x[0]:
                return x[0]

    def ask(self, s):
        """One ordinary step"""
        try:
            packages, call = len(self.job.packages), self.job.call(s)
        except (NotImplementedError, NotOffered) as error:
            from area_files import why_none
            return {"kind": "none", "why": why_none(error)}
        for p in self.job.packages[packages:]:
            self.say(f'load("{p}")')
        self.said = []
        self.say(f'(survey_start("then"), survey_result: errcatch({call}), survey_end("then", survey_result))')
        out = self.until("name")
        if out is None:
            return {"kind": "none", "why": "the session ended"}
        a = self.job.answer(s, {**out, "said": self.said})
        a.pop("shown", None)
        return a

    def end(self):
        if self.child.poll() is None:
            self.child.kill()
        self.child.wait()


def interrupt(job, s, folder, limit):
    for size in s["sizes"]:
        talk = Talk(job, folder, limit)
        try:
            for f in job.facts():
                talk.say(f)
            for b in s["before"]:
                talk.say(f"result_{b['name']}: {job.call(b)}")
            long = job.call(sized(s, size))
            for p in job.packages:
                talk.say(f'load("{p}")')
            talk.say('survey_start("ready")')
            if not talk.until("start"):
                return {"kind": "none", "why": "the session ended before the calculation"}
            memory, worst, rounds = [talk.megabytes()], 0.0, 0
            out = {"kind": "interrupt", "how": "Ctrl-C", "reaction": "never", "session": "ended", "then": [], "memory": "not measured", "size": size}
            while rounds < 3 and (not rounds or (talk.used() or 0) < 25):
                talk.say(f'(survey_long: {long}, survey_start("finished"))')
                if (got := talk.until("start", AFTER)) != "late":
                    break
                sent = talk.used() or 0
                for _ in range(s["interrupts"]):
                    talk.child.send_signal(signal.SIGINT)
                    time.sleep(0.05)
                talk.say('survey_start("back")')
                got = talk.until("start", SECONDS)
                if got == "late":
                    return described({**out, "session": "alive"})
                if got is None:
                    return described({**out, "reaction": "at once"})
                rounds, worst = rounds + 1, max(worst, (talk.used() or 0) - sent)
                memory.append(talk.megabytes())
            if not rounds:
                if got is None:
                    return {"kind": "none", "why": f"the session ended by itself: {' '.join(talk.said)[-150:]}"}
                continue
            then = [talk.ask(x) for x in s["then"]]
            return described({**out, "reaction": "at once" if worst < AT_ONCE else "seconds", "session": "ended" if {"kind": "none", "why": "the session ended"} in then else "alive", "then": then, "memory": level(memory)})
        finally:
            talk.end()
    return described({"kind": "interrupt", "how": "none", "reaction": "finished", "session": "alive", "then": [], "memory": "not measured"})


# ---------------------------------------------------------------- large expressions

def make(job, build, n):
    """The expression of size n"""
    for name in ("k", "z", "p", "q"):
        job.names.there[name] = f"{name}_1"
    w = job.w
    if "sum" in build:
        return f"apply(\"+\", makelist({w(build['sum'])}, k_1, 1, {n}))"
    if "fold" in build:
        return f"block([z_1: {w(build['start'])}], for k_1: 1 thru {n} do z_1: {w(build['fold'])}, z_1)"
    if "nest" in build:
        return f"block([z_1: {w(build['start'])}], for k_1: 1 thru {n} do z_1: {w(build['nest'])}, z_1)"
    if "matrix" in build:
        return f"genmatrix(lambda([p_1, q_1], {w(build['matrix'])}), {n}, {n})"
    if "text" in build:
        job.load("stringproc")
        return f'eval_string(simplode(makelist(ssubst(string(i_1), "k_1", "{w(build["text"])}"), i_1, 1, {n}), " + "))'
    if "letters" in build:
        return f'apply("+", makelist(k_1*concat(v_, k_1), k_1, 1, {n}))'
    return w(put(build["of"], "n", n))


def one_size(job, s, n):
    then, probe, name = s.get("then"), s["probe"], lambda v: job.names.there[v]
    lines = [f"e_1: {make(job, s['build'], n)}"]
    if then:
        lines.append("e_1: " + {"expand": lambda: "expand(e_1)", "determinant": lambda: "determinant(e_1)", "differentiate": lambda: f"diff(e_1, {name(then['variable'])})",
                                "integrate": lambda: f"integrate(e_1, {name(then['variable'])}, {job.w(then['from'])}, {job.w(then['to'])})", "matrix_power": lambda: f"e_1^^{then['power']}",
                                "coefficient": lambda: "ratcoef(" * len(then["powers"]) + "e_1" + "".join(f", {name(v)}, {k})" for v, k in then["powers"].items())}[then["operation"]]())
    if probe["kind"] == "terms":
        return [*lines, "string(length(e_1))"]
    if probe["kind"] == "digits":
        return [*lines, f"block([fpprec: {probe['digits']}], string(bfloat(e_1[{probe['entry'][0]}, {probe['entry'][1]}])))"]
    if "at" in probe:
        lines.append("e_1: subst(map(lambda([v_1], v_1 = 1), listofvars(e_1)), e_1)" if "*" in probe["at"] else f"e_1: subst([{', '.join(f'{name(v)} = {k}' for v, k in probe['at'].items())}], e_1)")
    m = probe["modulo"]
    return [*lines, f"e_1: ratsimp(e_1)", f"string(mod(num(e_1)*inv_mod(denom(e_1), {m}), {m}))"]


def grow(job, s, folder, limit):
    """Each size in a session of its own, with what is left of the time"""
    results, left = [], TOGETHER
    for n in s["sizes"]:
        if left < 1:
            results.append({"size": n, "ended": "time", "why": "no processor time left"})
            break
        lines = one_size(job, s, n)
        path = folder / f"size_{n}.mac"
        path.write_text("$\n".join([*(f'load("{p}")' for p in job.packages), 'survey_start("s")', f"survey_result: errcatch({', '.join(lines)})", 'survey_end("s", survey_result)', "quit()"]) + "$\n")
        child, got, said, most = MAIN.kernel(folder, int(left), path), None, [], 0
        import threading
        ended, used = [], [0]

        def watch():
            while child.poll() is None:
                now = processes.one(child.pid)
                if now:
                    used[0] = now[0]
                    if now[1] >> 20 > MEGABYTES:
                        ended.append("memory")
                        child.kill()
                time.sleep(0.1)
        threading.Thread(target=watch, daemon=True).start()
        for d, line in MAIN.read(child):
            if line:
                said.append(line)
            elif "name" in d:
                got = d
        child.wait()
        left -= used[0]
        text = got and "tree" in got and isinstance(got["tree"], list) and got["tree"][0] == "String" and got["tree"][1]
        if text and re.fullmatch(r"-?[\d.]+(b-?\d+)?", text):
            results.append({"size": n, "answer": text.replace("b", "e")})
            continue
        why = " ".join(said)[-150:] or f"exit {child.returncode}"
        end = ended[0] if ended else "time" if child.returncode in (-signal.SIGXCPU, -signal.SIGKILL) else "memory" if "eap exhausted" in why else "clean error" if got or "error" in why.lower() else "crash"
        results.append({"size": n, "ended": end, "why": {"memory": f"more than {MEGABYTES:,} MB", "time": f"{TOGETHER} s of processor time for all sizes"}.get(end, why)})
        break
    return described({"kind": "sizes", "results": results})


# ---------------------------------------------------------------- saved files

def save(job, s, folder, limit):
    """save with all writes the values and what is assumed as Lisp, and load reads it in a second session, which isn't told the assumptions."""
    if "first" in s:
        f = s["first"]
        e = f"block([fpprec: {f['digits'][0]}], bfloat({job.w(f['of'])}))" if f["operation"] == "evaluate" else job.call(f)
    else:
        e = make(job, s["grow"]["build"], s["grow"]["size"]) if "grow" in s else job.w(s["of"])
    file, mark = folder / "saved.lisp", folder / "mark"
    answer = lambda d: job.reader.read(d["tree"]) if d and "tree" in d else None
    talk = Talk(job, folder, limit)
    try:
        for x in [*(f'load("{p}")' for p in job.packages), *job.facts(), 'survey_start("s")', f"saved_1: {e}", 'survey_end("s", [saved_1])', f'save("{file}", all)', 'survey_start("written")']:
            talk.say(x)
        talk.until("start")
        before = answer(talk.until("name"))
        talk.until("start")
    finally:
        talk.end()
    if before is None or not file.exists():
        return {"kind": "none", "why": f"no answer: {' '.join(talk.said)[-150:]}"}
    data = file.read_text()
    if s.get("damaged") == "cut":
        file.write_text(data[:len(data) // 2])
    elif s.get("damaged") == "changed":
        at = data.upper().find("DSKSETQ $SAVED_1")  # the number 7 in the value itself
        file.write_text(data[:at] + data[at:].replace(" 7.", " 5.", 1))
    elif s.get("runs_code"):
        file.write_text(f'(with-open-file (o "{mark}" :direction :output) (print 1 o))\n')
    talk = Talk(job, folder, limit)
    job.names.there["saved"] = "saved_1"
    swap = lambda x: "saved" if x == ["ref", "saved"] else [x[0], *map(swap, x[1:])] if isinstance(x, list) and x[0] not in ("const", "decimal") else x
    error, after, then = None, None, []
    try:
        talk.say('survey_start("s")')
        talk.until("start")
        talk.said = []
        for x in (f'survey_result: errcatch(load("{file}"))', 'survey_end("s", errcatch(if survey_result = [] then error("not loaded") else saved_1))'):
            talk.say(x)
        got = talk.until("name")
        after = answer(got)
        if got is None or after is None or after == ["opaque", "saved_1"]:
            error = f"not opened: {' '.join(talk.said)[:150]}"
        elif not s.get("runs_code"):
            then = [talk.ask({**x, **({"of": swap(x["of"])} if "of" in x else {})}) for x in s["then"]]
    finally:
        talk.end()
    return described({"kind": "saved", "format": "save", "error": error if not s.get("runs_code") else None, "before": before, "after": None if error or s.get("runs_code") else after, "then": then, "ran_code": mark.exists() if s.get("runs_code") else None, "says_safe": False})


# ---------------------------------------------------------------- units

def unit(e):
    if isinstance(e, str):
        name = UNITS.get(e, e)
        if name == "one":
            return "1"
        if name not in KNOWN:
            raise NotOffered(f"the unit {e}", f"{MANUAL}, ezunits: known_units()")
        return name
    if isinstance(e, int):
        return str(e)
    if e[0] == "power":
        return f"({unit(e[1])})^({unit(e[2])})"
    return "(" + {"multiply": "*", "divide": "/"}[e[0]].join(map(unit, e[1:])) + ")"


def calculate_units(job, s):
    job.load("ezunits")
    held = []

    def quantities(e):
        if isinstance(e, list) and e[0] == "quantity":
            if isinstance(e[2], str) and e[2] in CONSTANTS:
                job.load("physical_constants")
                held.append(f"({job.p(e[1])}*constvalue({CONSTANTS[e[2]]}))")
            else:
                held.append(f"({job.p(e[1])} ` {unit(e[2])})")
            job.names.there[f"held {len(held)}"] = f"held_{len(held)}"
            return f"held {len(held)}"
        return [e[0], *map(quantities, e[1:])] if isinstance(e, list) and e[0] not in ("const", "decimal") else e
    text = re.sub(r"\bheld_(\d+)\b", lambda m: held[int(m[1]) - 1], job.w(quantities(s["of"])))
    if s.get("in", "one") == "one":
        text = f"({text}) `` 1" if "in" in s else text
        return f"block([q_1: {text}], [qty(q_1), units(q_1), 1])"
    wanted = unit(s["in"])
    return f"block([q_1: ({text}) `` {wanted}], [qty(q_1), units(q_1), ratsimp(units(q_1)/units(1 ` {wanted}))])"


def calculated(job, s, out):
    _, magnitude, units, same = out["tree"]
    value = job.reader.read(magnitude)
    if same != 1 or "in" not in s or s["in"] == "one" and units != 1 or "opaque" in str(value) or free(value, {"m", "s", "kg"}):
        return described({"kind": "left", "text": out["text"][:200]})
    return {**described({"kind": "quantity", "value": value, "unit": s["in"]}), "shown": out["text"][:2000]}


def absent(what, where=MANUAL):
    def refuse(*_):
        raise NotOffered(what, where)
    return refuse


def list_permutations(job, s):
    return f"cardinality(subset(permutations(makelist(i_1, i_1, 1, {job.w(s['of'])})), lambda([p_1], is(first(p_1) = 1))))"


CALLS = {"evaluate": evaluate, "compile_function": compile_function, "generate_code": generate_code, "plot": plot, "calculate_units": calculate_units, "list_permutations": list_permutations,
         "parallel": absent("several calculations at once"), "prove": absent("proofs for an independent proof checker"), "show_steps": absent("the steps of a calculation")}
ANSWERS = {"evaluate": evaluated, "compile_function": compiled, "generate_code": generated, "plot": plotted, "calculate_units": calculated}
WHOLE = {"interrupt": interrupt, "grow": grow, "save": save}

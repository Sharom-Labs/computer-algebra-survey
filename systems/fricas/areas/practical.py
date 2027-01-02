"""Practical features: digits, compiled functions, generated code, plots, interrupts, large expressions, and saved files.

Digits: numeric. Functions: makeFloatFunction, for one or two variables. Fortran: outputAsFortran. Plots: the points in the file that
gnuDraw writes for gnuplot. Interrupt: Ctrl-C at the prompt. Saving: )history )save, and )history )restore in a new session.
"""
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import convert
import processes
from adapter_parts import MANUAL, value
from area_files import NotOffered, why_none
from code_sandbox import run_code
from described import described
from session import AFTER, AT_ONCE, SECONDS, level
from sized_steps import put, sized

sys.set_int_max_str_digits(0)
MAIN = sys.modules["__main__"]  # the adapter
TOGETHER = 55  # seconds of processor time for all sizes of one problem together
MEGABYTES = 3300
DOUBLE = "::EXPR(INT)"


# ---------------------------------------------------------------- digits

def evaluate(job, s):
    """outputSpacing takes the spaces, which are written as _, out of the numbers, and outputGeneral(n) shows n digits. In the other style, every number of the question is a
    Float from the start, with digits(n) for the precision: numeric doesn't evaluate the special functions, but their Float versions do."""
    if job.style == "other":
        def floats(e):
            return ["as float", e] if isinstance(e, int) or e == ["const", "pi"] else e if isinstance(e, str) or e[0] in ("const", "decimal") else [e[0], e[1], ["as integer", e[2]]] if e[0] == "power" and isinstance(e[2], int) else [e[0], *map(floats, e[1:])]
        convert.WRITE["as float"], convert.WRITE["as integer"] = (lambda w, a: f"({w(a[0])}::Float)"), (lambda w, a: w(a[0]))
        return f"(outputSpacing(0); [(digits(n); outputGeneral(n); convert({job.p(floats(s['of']))}::Float)@String) for n in [{', '.join(map(str, s['digits']))}]])", {"all": "R"}
    return f"(outputSpacing(0); zz1 := {'saved' if s['of'] == 'saved' else job.e(s['of'])}; [(outputGeneral(n); convert(numeric(zz1, n))@String) for n in [{', '.join(map(str, s['digits']))}]])", {"all": "R"}


def evaluated(job, s, out):
    got = out["parts"].get("all")
    if not got:
        return None
    results = []
    for n, t in zip(s["digits"], got[1:]):
        t = (t[1] if isinstance(t, list) else str(t)).replace("E", "e")
        t = re.sub(r"[\s_]", "", t)
        results.append({"asked": n, "text": t} if re.fullmatch(r"-?\d*\.?\d+(e-?\d+)?|-?\d+\.(e-?\d+)?", t) else {"asked": n, "why": f"not a number: {t[:100]}"})
    return described({"kind": "digits", "results": results})


# ---------------------------------------------------------------- numbers

def compile_function(job, s):
    if len(s["variables"]) > 2:
        raise NotOffered("compiled functions of more than two variables", f"{MANUAL}MakeFloatCompiledFunction.html")
    names = [job.names.there[v] for v in s["variables"]]
    point = lambda p: ", ".join(f"({format(float(c), '.17e').replace('e+', 'e')})::DoubleFloat" for c in p)
    f = f"makeFloatFunction({job.e(s['of'])}, {', '.join(chr(39) + n for n in names)})"
    return f, {f"p{k}": f"R({point(p)})" for k, p in enumerate(s["points"])}


def compiled(job, s, out):
    """Each point for itself, because an error ends only its own line"""
    scalar = []
    for k, _ in enumerate(s["points"]):
        got = out["parts"].get(f"p{k}")
        if isinstance(got, str) and got.strip("-").lower() in ("nan", "infinity", "inf"):
            scalar.append(got.lower().replace("infinity", "inf"))
        elif got is None:
            scalar.append("error: an error instead of a number")
        else:
            v = job.reader.read(got)
            scalar.append(repr(float(v[1])) if isinstance(v, list) and v[0] == "decimal" else repr(-float(v[1][1])) if isinstance(v, list) and v[0] == "negate" else repr(float(v)) if isinstance(v, int) else f"error: not a number: {str(got)[:60]}")
    return described({"kind": "numbers", "scalar": scalar, "array": None, "shape": [], "why": "the compiled function takes no lists"})


def generate_code(job, s):
    if s["language"] != "Fortran":
        raise NotOffered(f"code in {s['language']}", f"{MANUAL}SpecialOutputPackage.html: outputAsFortran")
    return f'(outputAsFortran("result", {job.e(s["of"])}); 1)', {}


def generated(job, s, out):
    code = "\n".join(x for x in out["said"] if x)
    if "result" not in code:
        return None
    code = re.sub(r"\n\s*&\s*", "&\n&", code)  # the old fixed form marks the next line with & in column 6, also in the middle of a word
    back = {v: k for k, v in job.names.there.items()}
    code = re.sub(r"\b[A-Za-z]\w*\b", lambda m: back.get(m[0], m[0]), code)
    ran = re.sub(r"\bresult\b", "survey_f" if "f" in map(str.lower, s["variables"]) else "f", code)  # the name of our function there
    return described({"kind": "code", "language": s["language"], "code": code, "ran": run_code(s["language"], ran, s["variables"], s["points"], "statements")})


# ---------------------------------------------------------------- plots

def plot(job, s):
    return f'(gnuDraw({job.e(s["of"])}, {job.name(s)} = {job.p(s["from"])}..{job.p(s["to"])}, "plot.gnuplot"); 1)', {}


def plotted(job, s, out):
    if not Path(out["folder"], "plot.gnuplot").exists():
        return None
    lines = [[]]
    for row in Path(out["folder"], "plot.gnuplot").read_text().splitlines():
        try:
            x, y = map(float, row.split())
            lines[-1].append([x, y])
        except ValueError:
            if lines[-1]:
                lines.append([])
    return described({"kind": "plot", "lines": [x for x in lines if len(x) > 1], "points": [x[0] for x in lines if len(x) == 1]})


# ---------------------------------------------------------------- a conversation

class Talk:
    """FriCAS at its prompt. The command fricas is a script, and the program is its child."""

    def __init__(self, job, folder, limit):
        self.job, self.child, self.lines, self.pid = job, MAIN.kernel(folder, limit), queue.Queue(), None
        self.last = []  # what was printed at the end, when the session ended by itself

        def read():
            for x in MAIN.read(self.child):
                self.lines.put(x)
            self.lines.put(None)
        threading.Thread(target=read, daemon=True).start()
        for x in [*MAIN.QUIET, *(f"{y};" for y in job.first())]:
            self.say(x)
        self.mark("ready")
        self.until("ready")
        pid = self.child.pid
        while found := subprocess.run(["/usr/bin/pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split():
            pid = int(found[0])
        self.pid = pid

    def say(self, text):
        try:
            self.child.stdin.write(text + "\n")
            self.child.stdin.flush()
        except OSError:
            pass  # the session has ended, which until() sees

    def mark(self, key):
        self.say(f')lisp (progn (format t "~%@@{key} x ~d~%" (get-internal-run-time)) (finish-output))')

    def now(self):
        return processes.one(self.pid) if self.pid and self.child.poll() is None else None

    def used(self):
        now = self.now()
        return now and now[0]

    def megabytes(self):
        now = self.now()
        return now[1] >> 20 if now else 0

    def until(self, key, seconds=None):
        """What was printed before our next mark with this key; "late" after so many seconds of processor time; None at the end"""
        begin, said = self.used() or 0, []
        while True:
            try:
                x = self.lines.get(timeout=0.05)
            except queue.Empty:
                if seconds and (self.used() or 0) - begin > seconds:
                    return "late"
                continue
            if x is None or x[0][0] == "the end":
                self.last = x[1] if x else []
                return None
            said += x[1]
            if x[0][0] == key:
                return said

    def ask(self, s):
        """One ordinary step"""
        try:
            call, parts = self.job.parts(s)
        except (NotImplementedError, NotOffered) as error:
            return {"kind": "none", "why": why_none(error)}
        self.say(f"zzresultthen := {call};")
        self.mark("said")
        if (said := self.until("said")) is None:
            return {"kind": "none", "why": "the session ended"}
        found = {}
        for key, text in parts.items():
            self.say(re.sub(r"\bR\b", "zzresultthen", f"convert({text})@InputForm"))
            self.mark("part")
            lines = self.until("part")
            if lines and (form := MAIN.form_of(lines)) is not None:
                found[key] = form
        a = self.job.answer(s, {"parts": found, "text": "", "made": found != {"all": "zzresultthen"}, "said": [x.strip() for x in said]})
        a.pop("shown", None)
        return a

    def end(self):
        for pid in (self.pid, self.child.pid):
            if pid and self.child.poll() is None:
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
        self.child.wait()


def interrupt(job, s, folder, limit):
    for size in s["sizes"]:
        talk = Talk(job, folder, limit)
        try:
            for b in s["before"]:
                talk.say(f"zzresult{b['name']} := {job.parts(b)[0]};")
            long = job.parts(sized(s, size))[0]
            talk.mark("ready")
            if talk.until("ready") is None:
                return {"kind": "none", "why": "the session ended before the calculation"}
            memory, worst, rounds, got = [talk.megabytes()], 0.0, 0, []
            out = {"kind": "interrupt", "how": "Ctrl-C", "reaction": "never", "session": "ended", "then": [], "memory": "not measured", "size": size}
            while rounds < 3 and (not rounds or (talk.used() or 0) < 25):
                talk.say(f"zzlong := {long};")
                talk.mark("finished")
                if (got := talk.until("finished", AFTER)) != "late":
                    break
                sent = talk.used() or 0
                for _ in range(s["interrupts"]):
                    os.kill(talk.pid, signal.SIGINT)
                    time.sleep(0.05)
                talk.mark("back")
                got = talk.until("back", SECONDS)
                if got == "late":
                    return described({**out, "session": "alive"})
                if got is None:
                    return described({**out, "reaction": "at once"})
                rounds, worst = rounds + 1, max(worst, (talk.used() or 0) - sent)
                memory.append(talk.megabytes())
            if not rounds:
                if got is None:
                    return {"kind": "none", "why": "the session ended by itself"}
                if any("rror" in x for x in got):
                    return {"kind": "none", "why": MAIN.Job.trouble([x.strip() for x in got])}
                continue
            then = [talk.ask(x) for x in s["then"]]
            return described({**out, "reaction": "at once" if worst < AT_ONCE else "seconds", "session": "ended" if {"kind": "none", "why": "the session ended"} in then else "alive", "then": then, "memory": level(memory)})
        finally:
            talk.end()
    return described({"kind": "interrupt", "how": "none", "reaction": "finished", "session": "alive", "then": [], "memory": "not measured"})


# ---------------------------------------------------------------- large expressions

def make(job, build, n):
    """Lines that make the expression zze of size n"""
    for name in ("k", "z", "p", "q"):
        job.names.there[name] = f"zz{name}"
    convert.WRITE["min"], convert.WRITE["max"] = (lambda w, a: f"min({w(a[0])}, {w(a[1])})"), (lambda w, a: f"max({w(a[0])}, {w(a[1])})")  # of numbers, here
    w = job.w
    if "sum" in build:
        return [f"zze := reduce(+, [{job.p(build['sum'])}{DOUBLE} for zzk in 1..{n}])"]
    for kind in ("fold", "nest"):
        if kind in build:
            return [f"zzz : EXPR(INT) := {w(build['start'])}", f"for zzk in 1..{n} repeat zzz := {w(build[kind])}", "zze := zzz"]
    if "matrix" in build:
        return [f"zze := matrix([[{w(build['matrix'])} for zzq in 1..{n}] for zzp in 1..{n}])"]
    if "letters" in build:
        return [f"zze := reduce(+, [zzk*(subscript('v, [zzk])::POLY(INT)) for zzk in 1..{n}])"]
    if "text" in build:
        pieces = ", convert(zzk)@String, ".join(f'"{x}"' for x in w(build["text"]).split("zzk"))
        return [f'zzt := concat([concat([if zzk = 1 then "" else "+", {pieces}]) for zzk in 1..{n}])', "zze := interpret(parse(zzt)$InputForm)"]
    return [f"zze := {w(put(build['of'], 'n', n))}"]


def one_size(job, s, n):
    then, probe, name = s.get("then"), s["probe"], lambda v: job.names.there[v]
    lines = make(job, s["build"], n)
    if then:
        op = then["operation"]
        lines.append("zze := " + {"expand": lambda: "expand(zze)", "determinant": lambda: "determinant(zze)", "differentiate": lambda: f"D(zze, {name(then['variable'])})", "matrix_power": lambda: f"zze^{then['power']}",
                                  "integrate": lambda: f"integrate(zze, {name(then['variable'])} = {job.p(then['from'])}..{job.p(then['to'])})",
                                  "coefficient": lambda: f"coefficient(zze::POLY(INT), [{', '.join(name(v) for v in then['powers'])}], [{', '.join(map(str, then['powers'].values()))}])"}[op]())
    if probe["kind"] == "terms":
        return [*lines, "zzr := numberOfMonomials(zze::POLY(INT))"]
    if probe["kind"] == "digits":
        return [*lines, "outputSpacing(0)", f"zzr := convert(numeric(zze({probe['entry'][0]}, {probe['entry'][1]}), {probe['digits']}))@String"]
    if "at" in probe:
        lines.append("zze := eval(zze, [v = 1 for v in variables(zze)])" if "*" in probe["at"] else f"zze := eval(zze, [{', '.join(f'{name(v)} = {k}' for v, k in probe['at'].items())}])")
    m = probe["modulo"]
    return [*lines, "zzf := zze::FRAC(INT)", f"zzr := positiveRemainder(numer(zzf)*invmod(positiveRemainder(denom(zzf), {m}), {m}), {m})"]


def grow(job, s, folder, limit):
    """Each size in a session of its own, with what is left of the time"""
    results, left = [], TOGETHER
    for n in s["sizes"]:
        if left < 1:
            results.append({"size": n, "ended": "time", "why": "no processor time left"})
            break
        talk, ended, text, said = Talk(job, folder, int(left)), None, None, []
        try:
            lines = one_size(job, s, n)
            for x in lines:
                talk.say(x + ";")
            talk.mark("done")
            talk.say("zzr")
            talk.mark("value")
            done = threading.Event()

            def watch():
                nonlocal ended
                while not done.wait(0.1):
                    if talk.megabytes() > MEGABYTES:
                        ended = "memory"
                        talk.end()
                        return
            threading.Thread(target=watch, daemon=True).start()
            begin = talk.used() or 0
            said = talk.until("done", left)
            if said == "late":
                ended, said = "time", []
            elif said is not None and (got := talk.until("value")):
                form = MAIN.form_of(got)
                text = str(form[1]) if isinstance(form, list) else str(form)
            left -= (talk.used() or begin + left) - begin
            done.set()
        finally:
            talk.end()
        if text and re.fullmatch(r"-?[\d.]+(E-?\d+)?", text.replace("_", "").replace(" ", "")):
            results.append({"size": n, "answer": text.replace("_", "").replace(" ", "").replace("E", "e")})
            continue
        why = MAIN.Job.trouble([x.strip() for x in said or talk.last])
        end = ended or ("time" if talk.child.returncode in (-signal.SIGXCPU, 128 + signal.SIGXCPU, 128 + signal.SIGKILL) else "memory" if "eap exhausted" in why else "clean error" if text else "crash")
        results.append({"size": n, "ended": end, "why": {"memory": f"more than {MEGABYTES:,} MB", "time": f"{TOGETHER} s of processor time for all sizes"}.get(end, why)})
        break
    return described({"kind": "sizes", "results": results})


# ---------------------------------------------------------------- saved files

def with_program(data, mark):
    """The same file with a Lisp form that writes the file `mark`, in place of the name `saved`. The file begins with the place of its list of
    entries, and the list has the place of each entry, so the places behind the form move."""
    at, form = data.index(b"|saved|"), f'#.(progn (with-open-file (o "{mark}" :direction :output) (print 1 o)) (quote |saved|))'.encode()
    more, start = len(form) - len(b"|saved|"), int(data.split()[0])
    entries = re.sub(rb"(?<= )\d+(?=\))", lambda m: str(int(m.group()) + (more if int(m.group()) > at else 0)).encode(), data[start:])
    return str(start + more).encode().ljust(20) + data[20:at] + form + data[at + len(b"|saved|"):start] + entries


def save(job, s, folder, limit):
    """)history )save writes the values of the session, and )history )restore reads them in a second one."""
    if "first" in s:
        f = s["first"]
        lines = [f"saved := numeric({job.e(f['of'])}, {f['digits'][0]})" if f["operation"] == "evaluate" else f"saved := {job.parts(f)[0]}"]
    elif "grow" in s:
        lines = [*make(job, s["grow"]["build"], s["grow"]["size"]), "saved := zze"]
    else:
        lines = [f"saved := {job.w(s['of'])}"]
    if isinstance(s.get("of"), str):
        raise NotOffered("assumptions about symbols, which could be saved", f"{MANUAL}Symbol.html")
    job.names.there["saved"] = "saved"

    def look(talk):
        talk.say("convert(numberOfMonomials(numer(saved)))@InputForm" if "grow" in s else "convert(saved)@InputForm")  # a very long one would only be compared
        talk.mark("saved")
        lines = talk.until("saved")
        form = MAIN.form_of(lines) if lines else None
        return None if form is None or form == "saved" else job.reader.read(form)
    talk = Talk(job, folder, limit)
    try:
        for x in lines:
            talk.say(x + ";")
        talk.mark("made")
        said = talk.until("made")
        before = look(talk)
        talk.say(")history )save survey")
        talk.mark("written")
        talk.until("written")
    finally:
        talk.end()
    mark = folder / "mark"
    files = sorted(Path(folder, "survey.axh").rglob("*")) if Path(folder, "survey.axh").is_dir() else [Path(folder, "survey.axh")]
    files = [f for f in files if f.is_file()]
    if before is None or not files:
        return {"kind": "none", "why": f"no answer: {' '.join(x.strip() for x in said or [])[:150]}"}
    largest = max(files, key=lambda f: f.stat().st_size)
    data = largest.read_bytes()
    if s.get("damaged") == "cut":
        largest.write_bytes(data[:len(data) // 2])
    elif s.get("damaged") == "changed":
        # a coefficient of the value in the newest entry: an older entry has the value too, and isn't the one that counts
        at = max(map(int, re.findall(rb" (\d+)(?=\))", data[int(data.split()[0]):])))
        largest.write_bytes(data[:at] + data[at:].replace(b" . 7)", b" . 5)", 1))
    elif s.get("runs_code"):
        largest.write_bytes(with_program(data, mark))
    talk = Talk(job, folder, limit)
    swap = lambda x: "saved" if x == ["ref", "saved"] else [x[0], *map(swap, x[1:])] if isinstance(x, list) and x[0] not in ("const", "decimal") else x
    error, then = None, []
    try:
        talk.say(")history )restore survey")
        talk.mark("opened")
        said = talk.until("opened")
        after = look(talk)
        if after is None:
            error = f"not opened: {' '.join(x.strip() for x in said or [])[:150]}"
        else:
            then = [talk.ask({**x, **({"of": swap(x["of"])} if "of" in x else {})}) for x in s["then"]]
    finally:
        talk.end()
    return described({"kind": "saved", "format": ")history )save", "error": error if not s.get("runs_code") else None, "before": before, "after": after, "then": then, "ran_code": mark.exists() if s.get("runs_code") else None, "says_safe": False})


def absent(what, where=MANUAL):
    def refuse(*_):
        raise NotOffered(what, where)
    return refuse


CALLS = {"list_permutations": lambda job, s: f"entries(complete(permutations({s['of']})))", "evaluate": evaluate, "compile_function": compile_function, "generate_code": generate_code, "plot": plot, "calculate_units": absent("units"),
         "parallel": absent("several calculations at once"), "prove": absent("proofs for an independent proof checker"), "show_steps": absent("the steps of a calculation")}
ANSWERS = {"evaluate": evaluated, "compile_function": compiled, "generate_code": generated, "plot": plotted}
WHOLE = {"interrupt": interrupt, "grow": grow, "save": save}

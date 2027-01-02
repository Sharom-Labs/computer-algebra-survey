"""FriCAS. One process per problem: it starts in half a second, so nothing can be left from the problem before.

FriCAS has no assumptions about symbols. Its expressions are in general complex; an integral between bounds is asked for with the
option "noPole" in the other style, which tells FriCAS that there is no pole on the way.
An answer that isn't right is asked for again in the other style, with the second function that the documentation has for the same
purpose: normalize after simplify, solve after radicalSolve, complexIntegrate after integrate, and so on. survey.py keeps the first that
is right, and lists the other with it.
Answers are read from their InputForm, which is the form in which FriCAS itself would read them. Every answer carries its call, as a
reader can type it.
"""
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

import area_files
import convert
from adapter_parts import NONE, free, unsolved, value
from convert import MANUAL, Names, Reader, write
from expressions import walk

HERE = Path(__file__).parent
# A file in areas/ may define HEADS {head: FriCAS's name}, WRITE and READ (see convert.py),
# CALLS {operation: function(job, step) -> call, or None}, ANSWERS {operation: function(job, step, out) -> answer, or None},
# and WHOLE {operation: function(job, step, folder, limit) -> answer} for what needs more than one call.
# A call is a text, or (text, {name: expression}): the parts of its result R that are read, each in its InputForm.
TABLES, STEPS, _ = area_files.load(HERE / "areas", ("HEADS", "WRITE", "READ"), ("CALLS", "ANSWERS", "WHOLE"))
convert.HEADS.update(TABLES["HEADS"])
convert.BACK.update({v: k for k, v in TABLES["HEADS"].items()})
convert.WRITE.update(TABLES["WRITE"])
convert.READ.update(TABLES["READ"])
PLACES = "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"  # FriCAS starts with a script of the shell
QUIET = [")set messages type off", ")set messages time off", ")set messages autoload off", ")set breakmode resume", ")set output length 200"]
COMMON = re.compile(r"^(Perhaps|Use HyperDoc|Browse|to learn|issue|HyperDoc|\)display|\)what|or \"\$\"|package-calling|Cannot find a definition|Continuing to read the file)")


def program(given):
    for p in [given] if given else json.loads((HERE / "system.json").read_text())["program"]:
        if p and shutil.which(p, path=PLACES):
            return shutil.which(p, path=PLACES)
    sys.exit("FriCAS was not found.")


class Job:
    def __init__(self, job):
        p, way = job["problem"], job["way"]
        self.symbols = {**p["symbols"], **way.get("symbols", {})}
        self.options = {**p.get("options", {}), **way.get("options", {})}
        self.functions = p.get("functions", [])
        self.names, self.steps = Names(self.symbols, self.functions), way["steps"]
        self.reader = Reader(self.names)
        self.assume, self.style = p.get("assume", []), job.get("style", "usual")
        self.calls = {}
        if self.steps[-1]["operation"] in STEPS["WHOLE"]:
            return
        self.names.option = ', "noPole"' if self.style == "other" else ""
        for s in self.steps:
            self.calls[s["name"]] = self.parts(s)
        if self.style == "other":
            self.style, self.names.option, other = "usual", "", self.calls
            if all(self.parts(s)[0] == other[s["name"]][0] for s in self.steps):
                self.steps = []  # nothing else to ask in this style
            self.style = "other"

    def w(self, e, least=convert.LOOSE):
        return write(e, self.names, least)

    def p(self, e):
        """In brackets, unless it is one thing anyway"""
        return self.w(e, convert.ATOM)

    def e(self, x):
        """As an Expression, where FriCAS would take a fraction of polynomials for something else. With %i, its coefficients are complex."""
        text = self.w(x).removesuffix("::EXPR(INT)") if isinstance(x, list) and x[0] == "integral" else self.p(x)
        return f"{text}::EXPR({'COMPLEX INT' if ['const', 'i'] in list(walk(x)) else 'INT'})"

    def name(self, s, key="variable"):
        return self.names.there[s[key]]

    def first(self):
        """Unknown functions have to be declared."""
        return [f"{self.names.there[f]} := operator '{self.names.there[f]}" for f in self.functions]

    def script(self):
        mark = lambda key, name: f')lisp (progn (format t "~%@@{key} {name} ~d~%" (get-internal-run-time)) (finish-output))'
        lines = [*QUIET, *(f"{x};" for x in self.first())]
        for s in self.steps:
            n, r = s["name"], f"zzresult{s['name']}"
            call, parts = self.calls[n]
            lines += [mark("start", n), f"{r} := {call};", mark("end", n)]
            for key, text in parts.items():
                lines += [mark(f"part-{key}", n), re.sub(r"\bR\b", r, f"convert({text})@InputForm")]
            lines += [mark("text", n), r, mark("done", n)]
        return "\n".join(lines) + "\n"

    def parts(self, s):
        call = self.call(s)
        return call if isinstance(call, tuple) else (call, {"all": "R"})

    def call(self, s):
        """The call that the documentation recommends for this operation."""
        op, other = s["operation"], self.style == "other"
        if call := area_files.first(STEPS["CALLS"].get(op, []), self, s):
            return call
        g = {k: self.w(v) for k, v in s.items() if k in ("of", "to", "at")}
        x = self.names.there.get(s.get("variable"))
        if op == "integrate":
            if "from" in s:
                return f"integrate({self.e(s['of'])}, {x} = {convert.segment(self.w, s['from'], s['to'])}{', "noPole"' if other else ''})"
            return f"{'complexIntegrate' if other else 'integrate'}({self.e(s['of'])}, {x})"
        if op == "limit":
            to = f"{x} = {g['to']}"
            if self.symbols.get(s["variable"], {}).get("domain") == "complex" or s["to"] == ["const", "zoo"]:
                return f"complexLimit({self.e(s['of'])}, {to})"
            if s.get("side", "both") != "both":
                return f'limit({self.e(s["of"])}, {to}, "{s["side"]}")'
            return f"limit({self.e(s['of'])}, {to})", {"all": "R", "left": "R.leftHandLimit", "right": "R.rightHandLimit"}
        if op == "sum":
            if any(["const", "oo"] in list(walk(s[k])) for k in ("from", "to")):
                raise convert.NotOffered("infinite sums", f"{MANUAL}FunctionSpaceSum.html")
            return f"sum({self.e(s['of'])}, {x} = {convert.segment(self.w, s['from'], s['to'])})"
        if op == "differentiate":
            if not isinstance(s.get("order", 1), int):
                raise convert.NotOffered("derivatives whose order is a symbol", f"{MANUAL}Expression.html")
            return f"D({self.e(s['of'])}, {x}{', ' + self.w(s['order']) if s.get('order', 1) != 1 else ''})"
        if op == "substitute":
            return f"eval({self.e(s['of'])}, [{', '.join(f'{self.w(a)} = {self.w(b)}' for a, b in s['replace'])}])"
        if op == "decide":
            if s["claim"][0] != "eq":
                raise convert.NotOffered("decisions about inequalities and formulas of logic", f"{MANUAL}Expression.html")
            if s.get("structural"):
                return f"test({self.w(s['claim'])})"
            return f"normalize({self.e(['subtract', *s['claim'][1:]])})"
        if op in ("simplify", "trigsimp"):
            return f"{'normalize' if other else 'simplify'}({self.e(s['of'])})"
        if op == "expand":
            return f"expand({self.e(s['of'])})"
        if op == "eigenvalues":
            return f"concat [[v.radval for i in 1..v.radmult] for v in radicalEigenvectors({g['of']})]"
        plain = {"factor": "factor", "compute": "", "determinant": "determinant", "inverse": "inverse"}
        if op in plain:
            return f"{plain[op]}({g['of']})"
        raise NotImplementedError(op)

    # ------------------------------------------------------------ answers

    def answer(self, s, out):
        whole = out["parts"].get("all")
        shown = out["text"] = (convert.linear(whole) if whole is not None else ", ".join(f"{k} = {convert.linear(v)}" for k, v in out["parts"].items()) or re.sub(r"\s+", " ", out["text"]))[:2000]
        if not out["made"] or ">> Error detected" in out["text"]:
            return {**NONE, "why": self.trouble([*out["said"], *re.sub(r"^ *zzresult\w+$", "", out["text"]).split("\n")])}
        if whole == ["String", "failed"]:
            return unsolved('"failed"')
        if whole == ["String", "potentialPole"]:
            return {**NONE, "why": "can't decide: \"potentialPole\"", "shown": shown}
        if given := area_files.first(STEPS["ANSWERS"].get(s["operation"], []), self, s, out):
            return {"shown": shown, **given}
        op, r = s["operation"], self.reader.read
        if op == "limit" and whole is None and "left" in out["parts"]:
            sides = [out["parts"].get(k) for k in ("left", "right")]
            if None in sides or ["String", "failed"] in sides:
                return unsolved(shown)
            return {**NONE, "why": f"the limit does not exist ({shown})", "shown": shown}
        if whole is None:
            return {**NONE, "why": f"Unreadable: {shown[:200]}", "shown": shown}
        if op == "decide":
            if whole in ("true", "false"):
                return {"kind": "truth", "value": whole == "true", "shown": shown}
            tree = r(whole)
            if tree == 0:
                return {"kind": "truth", "value": True, "shown": f"{shown}: the difference is 0"}
            if isinstance(tree, int):
                return {"kind": "truth", "value": False, "shown": f"{shown}: the difference isn't 0"}
            return {**NONE, "why": f"can't decide: the difference is {shown[:200]}", "shown": shown}
        tree = r(whole)
        if op == "limit" and any(isinstance(x, list) and x[0] in ("at", "derivative", "partial") and not free(x, self.functions) for x in walk(tree)):
            return unsolved(shown)  # the derivative of conjugate, for example, which FriCAS only writes down
        if op == "laplace_transform" and any(x == "laplace" for x in walk(tree)):
            return unsolved(shown)
        if op == "eigenvalues":
            return {"kind": "values", "values": tree[1:], "shown": shown}
        if op == "integrate" and isinstance(tree, list) and tree[0] == "list":
            if "from" in s:
                return {**NONE, "why": f"can't decide: gives {len(tree) - 1} answers, for different signs of the parameters, and doesn't say which one holds when", "shown": shown}
            tree = tree[1]  # each of them is an antiderivative
        return {"kind": "value", "value": tree, "shown": shown}

    @staticmethod
    def trouble(said):
        """Why there is no answer, from what was printed"""
        text = " ".join(x for x in said if not COMMON.match(x))
        if m := re.search(r">> Error detected within library code: *(.*)", text):
            return f"FriCAS's error: {m[1][:250]}"
        if m := re.search(r"Cannot convert the value from type (failed|potentialPole) to", text):  # inside of another call
            return "unsolved: \"failed\"" if m[1] == "failed" else "can't decide: \"potentialPole\""
        if re.search(r"named elt having 2 argument.*\bfailed Variable", text):  # a part of a solution that wasn't found
            return "unsolved: \"failed\""
        if "but none was determined to be applicable" in text or "There are no library operations" in text or "There are no exposed library operations" in text:
            return f"FriCAS's error: {text[:300]}"
        return f"FriCAS's error: {text[:250] or 'without a message'}"


def kernel(folder, limit, lines=None):
    """FriCAS with a file of lines, or, without one, in conversation: then it reads lines from us."""
    command = [program(os.environ.get("SURVEY_PROGRAM")), "-nosman"]
    if lines is not None:
        path = Path(folder) / "job.input"
        path.write_text(lines)
        command += ["-eval", f")read {path} )quiet", "-eval", ")quit"]
    return subprocess.Popen(command, cwd=folder, env={**os.environ, "PATH": PLACES}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL if lines is not None else subprocess.PIPE, text=True, errors="replace",
                            preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CPU, (limit, limit + 1)))


def ended(child, said):
    """Our own end is the same as FriCAS's, so that survey.py sees a time limit as one."""
    if child.returncode in (-signal.SIGXCPU, -signal.SIGKILL, 128 + signal.SIGXCPU, 128 + signal.SIGKILL):
        os.kill(os.getpid(), signal.SIGXCPU)
    sys.exit(f"FriCAS stopped with exit {child.returncode}: {' '.join(said)[-150:]}")


def read(child):
    """What FriCAS prints: (our mark, its lines before that), one after the other"""
    lines = []
    for line in child.stdout:
        line = re.sub(r"^(\(\d+\) -> *)+", "", line.rstrip("\n"))
        if line.startswith("@@"):
            yield line[2:].split(), lines
            lines = []
        elif re.match(r"Type HELP for debugger help|fatal error encountered in SBCL|Welcome to LDB|ldb>", line):  # FriCAS is gone: what answers now is the Lisp below it
            break
        elif line.strip() and not re.match(r" *Value = |\(\d+\) -> *$", line):
            lines.append(re.sub(r"/(?:Users|home|private|tmp|var|opt|usr|Applications)/(?:[^\s/\"]+/)*", "", line))
    yield ["the end"], lines


def text_of(lines):
    """One answer: without its number"""
    if lines and (m := re.match(r" *\(\d+\)", lines[0])):
        lines = [" " * m.end() + lines[0][m.end():], *lines[1:]]
    left = min((len(x) - len(x.lstrip()) for x in lines), default=0)
    return "\n".join(x[left:].rstrip() for x in lines).strip("\n")


def form_of(lines):
    """One InputForm, or None if FriCAS printed a message instead"""
    text = re.sub(r"^ *\(\d+\)", "", "\n".join(lines), count=1)
    if not lines or not re.match(r" *\(\d+\)", lines[0]):
        return None
    try:
        return convert.parse(text)
    except (ValueError, IndexError):
        return None


def main():
    job = json.load(sys.stdin)
    out, limit = {"version": json.loads((HERE / "system.json").read_text())["version"], "steps": []}, job["cpu_seconds"]
    show = lambda: print(json.dumps(out), flush=True)
    last = job["way"]["steps"][-1]
    with tempfile.TemporaryDirectory() as folder:
        try:
            work = Job(job)
            if whole := STEPS["WHOLE"].get(last["operation"]):  # more than one call in one session
                if work.style == "usual":
                    out["at_step"] = last["name"]
                    show()
                    out = {"steps": [{"name": last["name"], **whole[0](work, last, Path(folder), limit)}]}
                return show()
        except (NotImplementedError, area_files.NotOffered) as error:
            out = {"steps": [{"name": last["name"], **NONE, "why": area_files.why_none(error), "seconds": 0}]}
            return show()
        if not work.steps:  # nothing else to ask in this style
            return show()
        steps = {s["name"]: s for s in work.steps}
        child = kernel(folder, limit, work.script())
        found = {"parts": {}}
        for mark, lines in read(child):
            key, name, ticks = mark if len(mark) == 3 else ("the end", None, 0)
            before = found.pop("next", None)  # what the lines that end here belong to
            if before == "call":
                found["said"] = [x.strip() for x in lines]
            elif before == "text":
                found["text"] = text_of(lines)
                found["made"] = found["text"].strip() != f"zzresult{name}"  # else it is still only a name
            elif before and before.startswith("part-"):
                if (form := form_of(lines)) is not None:
                    found["parts"][before[5:]] = form
            if key == "start":
                if found.get("version_checked") is None and (m := re.search(r"FriCAS (\d+\.\d+\.\d+)", " ".join(lines))):
                    out["version"] = m[1]
                out["at_step"], found = name, {"parts": {}, "folder": folder, "next": "call", "ticks": int(ticks), "version_checked": True}
                show()
            elif key == "end":
                found["seconds"] = (int(ticks) - found["ticks"]) / 1e6
            elif key == "text":
                found["next"] = "text"
            elif key.startswith("part-"):
                found["next"] = key
            elif key == "done":
                out.pop("at_step", None)
                answer = work.answer(steps[name], found)
                out["steps"].append({"name": name, **answer, "call": "; ".join([*work.first(), work.calls[name][0]])[:4000], "seconds": found["seconds"]})
                if answer["kind"] == "none" or len(out["steps"]) == len(work.steps):
                    child.kill()
                    return show()
                show()
        child.wait()
        ended(child, [x.strip() for x in lines])


if __name__ == "__main__":
    main()

"""Maxima. One process per problem: it starts in less than a tenth of a second, so nothing can be left from the problem before.

What a problem says about its symbols is given beforehand with assume and declare. If Maxima still asks a question, such as
"Is a positive or negative?", nobody answers, and the question is written down as the reason why there is no answer.
Maxima takes a symbol as real unless it is declared complex. Its option domain: complex, for powers, is left at the default.
An answer that isn't right is asked for again in two other ways, if the problem allows them: "plain", without what the problem says
about its symbols, and "other", with the second function that the manual has for the same purpose: to_poly_solve after solve,
contrib_ode after ode2, risch after integrate, and so on. survey.py keeps the first that is right, and lists the others with it.
Every answer carries its call, as a reader can type it.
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
from adapter_parts import NONE
from convert import Names, Reader, write

HERE = Path(__file__).parent
# A file in areas/ may define HEADS {head: Maxima's name}, WRITE and READ (see convert.py),
# CALLS {operation: function(job, step) -> call, or None}, ANSWERS {operation: function(job, step, out) -> answer, or None},
# and WHOLE {operation: function(job, step, folder, limit) -> answer} for what needs more than one call.
TABLES, STEPS, _ = area_files.load(HERE / "areas", ("HEADS", "WRITE", "READ"), ("CALLS", "ANSWERS", "WHOLE"))
convert.HEADS.update(TABLES["HEADS"])
convert.BACK.update({v: k for k, v in TABLES["HEADS"].items()})
convert.WRITE.update(TABLES["WRITE"])
convert.READ.update(TABLES["READ"])
PLACES = "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"  # Maxima starts a Lisp, which may be in one of these
QUESTION = re.compile(r"^\s*((?:Is|Are|Does|Do|Can|What|Which|Enter)\b.*\?)\s*$")


def program(given):
    for p in [given] if given else json.loads((HERE / "system.json").read_text())["program"]:
        if p and shutil.which(p):
            return shutil.which(p)
    sys.exit("Maxima was not found.")


class Job:
    def __init__(self, job):
        p, way = job["problem"], job["way"]
        self.symbols = {**p["symbols"], **way.get("symbols", {})}
        self.options = {**p.get("options", {}), **way.get("options", {})}
        self.names, self.steps = Names(self.symbols, p.get("functions", [])), way["steps"]
        self.reader = Reader(self.names)
        self.assume, self.style, self.packages = p.get("assume", []), job.get("style", "usual"), []
        self.calls = {}
        if self.steps[-1]["operation"] in STEPS["WHOLE"]:
            return
        for s in self.steps:
            self.calls[s["name"]] = self.call(s)
        if self.style == "plain" and not self.facts():
            self.steps = []
        if self.style == "other":
            self.style, other = "usual", self.calls
            if all(self.call(s) == other[s["name"]] for s in self.steps):
                self.steps = []
            self.style = "other"

    def w(self, e, equal="=", least=convert.LOOSE):
        return write(e, self.names, equal, self.options.get("decimals") != "float", least)

    def p(self, e):
        """In brackets, unless it is one thing anyway"""
        return self.w(e, least=convert.ATOM)

    def name(self, s, key="variable"):
        return self.names.there[s[key]]

    def load(self, package):
        """The manual says to load the package first."""
        if package not in self.packages:
            self.packages.append(package)

    def facts(self):
        """What the problem says about its symbols. An "or" can't be given to assume."""
        declared, assumed = [], []
        for name, d in self.symbols.items():
            v, sign = self.names.there[name], d.get("sign")
            if d["domain"] in ("integer", "natural", "complex"):
                declared.append(f"declare({v}, {'complex' if d['domain'] == 'complex' else 'integer'})")
            if d["domain"] == "natural" and not sign:
                sign = "nonnegative"
            if sign and d["domain"] != "boolean":
                assumed.append({"positive": f"{v} > 0", "negative": f"{v} < 0", "nonnegative": f"{v} >= 0", "nonzero": f"notequal({v}, 0)"}[sign])
        assumed += [self.w(a, "equal") for a in self.assume if '"or"' not in json.dumps(a) and '"not"' not in json.dumps(a)]
        return [*declared, *([f"assume({', '.join(assumed)})"] if assumed else [])]

    def before(self):
        return [*(f'load("{p}")' for p in self.packages), *(self.facts() if self.style != "plain" else [])]

    def script(self):
        lines = ["display2d: false", "linel: 100000", *self.before()]
        for s in self.steps:
            n = s["name"]
            lines += [f'survey_start("{n}")', f"survey_result: errcatch({self.calls[n]})", *(["survey_keep(survey_result)"] if s["operation"] == "plot" else []), f'survey_end("{n}", survey_result)', f"if survey_result = [] then quit()", f"result_{n}: first(survey_result)"]
        return "$\n".join([*lines, "quit()"]) + "$\n"

    def call(self, s):
        """The call that the manual recommends for this operation."""
        op, other = s["operation"], self.style == "other"
        if call := area_files.first(STEPS["CALLS"].get(op, []), self, s):
            return call
        g = {k: self.w(v) for k, v in s.items() if k in ("of", "from", "to", "at")}
        x = self.names.there.get(s.get("variable"))
        if op == "integrate":
            if "from" in s:
                return f"{'ldefint' if other else 'integrate'}({g['of']}, {x}, {g['from']}, {g['to']})"
            return f"{'risch' if other else 'integrate'}({g['of']}, {x})"
        if op == "limit":
            side = {"both": "", "left": ", minus", "right": ", plus"}[s.get("side", "both")]
            return f"{'tlimit' if other else 'limit'}({g['of']}, {x}, {g['to']}{side if g['to'] not in ('inf', 'minf') else ''})"
        if op == "sum":
            self.load("simplify_sum")
            return f"simplify_sum(sum({g['of']}, {x}, {g['from']}, {g['to']}))"
        if op == "differentiate":
            return f"diff({g['of']}, {x}, {self.w(s.get('order', 1))})"
        if op == "substitute":
            rules = ", ".join(f"{self.w(a)} = {self.w(b)}" for a, b in s["replace"])
            if len(s["replace"]) == 1:
                return f"subst({rules}, {g['of']})"
            self.load("opsubst")
            return f"psubst([{rules}], {g['of']})"  # all at once
        if op == "decide":
            if s.get("structural"):
                return f"is({self.w(s['claim'])})"
            if other and s["claim"][0] == "eq":
                return f"is(equal(radcan(trigsimp({self.w(['subtract', *s['claim'][1:]])})), 0))"
            return f"is({self.w(s['claim'], 'equal')})"
        if op in ("simplify", "trigsimp"):
            return f"factor(ratsimp(trigreduce({g['of']})))" if other else f"radcan(trigsimp({g['of']}))" if op == "simplify" else f"trigsimp({g['of']})"
        plain = {"expand": "expand", "factor": "factor", "compute": "", "determinant": "determinant", "inverse": "invert", "eigenvalues": "eigenvalues"}
        if op in plain:
            return f"{plain[op]}({g['of']})"
        raise NotImplementedError(op)

    # ------------------------------------------------------------ answers

    def readable(self, text):
        return text[:2000]

    def answer(self, s, out):
        if "tree" not in out:
            return {**NONE, "why": self.trouble(out["said"], s["operation"])}
        shown = self.readable(out["text"])
        if given := area_files.first(STEPS["ANSWERS"].get(s["operation"], []), self, s, out):
            return {"shown": shown, **given}
        tree, op, r = out["tree"], s["operation"], self.reader.read
        if op == "decide":
            return {"kind": "truth", "value": tree == "true", "shown": shown} if tree in ("true", "false") else {**NONE, "why": f"can't decide: {shown[:200]}", "shown": shown}
        if op == "eigenvalues" and tree[0] == "MLIST" and isinstance(tree[1], list):
            return {"kind": "values", "values": [r(v) for v, n in zip(tree[1][1:], tree[2][1:]) for _ in range(n)], "shown": shown}
        if tree in ("$UND", "$IND") and op == "limit":
            return {**NONE, "why": f"the limit does not exist ({shown})", "shown": shown}
        if tree in ("$UND", "$IND"):
            return {**NONE, "why": f"the value does not exist ({shown})", "shown": shown}
        return {"kind": "value", "value": r(tree), "shown": shown}

    @staticmethod
    def trouble(said, operation=""):
        """Why there is no answer, from what was printed. That an integral inside of another calculation is divergent says nothing about that."""
        for line in said:
            if m := QUESTION.match(line):
                return f"can't decide: asks \"{m[1][:200]}\", and nobody answers"
        said = [x for x in said if not x.startswith("-- an error")]
        text = " ".join(said)
        if "is divergent" in text and operation not in ("potential", "vector_potential", "solve_ode", "solve"):
            return f"does not converge: {text[:200]}"
        return f"Maxima's error: {text[:250] or 'without a message'}"


def clean(text):
    """A line that Maxima printed, without places on this machine"""
    return re.sub(r'/(?:Users|home|private|tmp|var|opt|usr|Applications)/(?:[^\s/"]+/)*', "", text).strip()


def kernel(folder, limit, script=None):
    """Maxima with a script, or, without one, in conversation: then it reads lines from us."""
    start = f'load("{HERE}/answers.lisp")$ ' + (f'load("{script}")$ quit()$' if script else "display2d: false$ linel: 100000$")
    return subprocess.Popen([program(os.environ.get("SURVEY_PROGRAM")), "--very-quiet", "--no-init", f"--userdir={folder}", "-r", start], cwd=folder, env={**os.environ, "PATH": PLACES, "MAXIMA_TEMPDIR": str(folder)}, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL if script else subprocess.STDOUT, stdin=subprocess.DEVNULL if script else subprocess.PIPE, text=True, errors="replace", preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_CPU, (limit, limit + 1)))


def ended(child, limit, said):
    """Our own end is the same as Maxima's, so that survey.py sees a time limit as one."""
    if child.returncode in (-signal.SIGXCPU, -signal.SIGKILL):
        os.kill(os.getpid(), signal.SIGXCPU)
    sys.exit(f"Maxima stopped with exit {child.returncode}: {' '.join(said)[-150:]}")


def read(child):
    """What Maxima prints: (our line, None) or (None, its own line)"""
    for line in child.stdout:
        if line.startswith("@@"):
            yield json.loads(line[2:]), None
        elif re.match(r"Type HELP for debugger help|fatal error encountered in SBCL|Welcome to LDB|ldb>", line):  # Maxima is gone: what answers now is the Lisp below it
            child.kill()
            return
        elif (line := clean(line)) and not line.startswith("load("):
            yield None, line


def main():
    job = json.load(sys.stdin)
    out, limit = {"steps": []}, job["cpu_seconds"]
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
        steps, said, path = {s["name"]: s for s in work.steps}, [], Path(folder) / "job.mac"
        path.write_text(work.script())
        child = kernel(folder, limit, path)
        for d, line in read(child):
            if line:
                said.append(line)
            elif "version" in d:
                out["version"] = d["version"]
            elif "start" in d:
                out["at_step"], said = d["start"], []
                show()
            else:
                out.pop("at_step", None)
                answer = work.answer(steps[d["name"]], {**d, "said": said})
                messages = [] if answer["kind"] == "none" or steps[d["name"]]["operation"] == "generate_code" else [f"warning: {x[:200]}" for x in said[:5]]
                out["steps"].append({"name": d["name"], **answer, **({"claims": [*messages, *answer.get("claims", [])]} if messages or answer.get("claims") else {}), "call": "$ ".join([*work.before(), work.calls[d["name"]]])[:4000], "seconds": d["milliseconds"] / 1000})
                if answer["kind"] == "none" or len(out["steps"]) == len(work.steps):
                    return show()
                show()
        child.wait()
        ended(child, limit, said)


if __name__ == "__main__":
    main()

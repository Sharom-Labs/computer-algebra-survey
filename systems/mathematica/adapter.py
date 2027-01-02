"""Mathematica or the Wolfram Engine. One kernel per job.

The assumptions of a problem are given once, as $Assumptions, which Integrate, Sum, Limit, FullSimplify, Refine, and Solve use.
DSolve is asked without any, because its Assumptions are meant for parameters, and $Assumptions about the variables can spoil its answer.
An answer that isn't right is asked for again in two other styles: "plain", without assumptions, and "option", with the
assumptions as the option of the function, and for Solve with MaxExtraConditions -> All. survey.py keeps the first that is right, and lists the others with it.
Every answer carries its call, with the names of the problem, so that a reader can repeat it.
If Solve returns unevaluated, or says that inverse functions may have lost solutions, it is asked again with Method -> Reduce,
as its message recommends.
"""
import itertools
import json
import os
import re
import resource
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import area_files
import convert
from convert import Names, Reader, write

# A file in areas/ may define HEADS {head: Wolfram head}, WRITE and READ (see convert.py), HELP (text in the Wolfram Language),
# CALLS {operation: function(job, step) -> call, or None}, and ANSWERS {operation: function(job, step, out) -> answer, or None},
# and BROKEN_OFF {operation: function(step, finished, ended, why) -> answer} for a kernel that ends in the middle of a step with several parts.
TABLES, STEPS, MODULES = area_files.load(Path(__file__).parent / "areas", ("HEADS", "WRITE", "READ"), ("CALLS", "ANSWERS", "BROKEN_OFF"))
convert.HEADS.update(TABLES["HEADS"])
convert.BACK.update({v: k for k, v in TABLES["HEADS"].items()})
convert.WRITE.update(TABLES["WRITE"])
convert.READ.update(TABLES["READ"])

OWN_OPTION = ("Integrate", "Sum", "Product", "Limit", "Series", "FullSimplify", "Simplify", "Refine", "DSolve", "DSolveValue", "Asymptotic", "AsymptoticIntegrate", "AsymptoticSum",
              "FourierTransform", "InverseFourierTransform", "LaplaceTransform", "InverseLaplaceTransform", "ZTransform", "MellinTransform", "InverseMellinTransform", "Residue")  # functions with an option Assumptions
TAKEN = set("C D E I K N O".split())  # one-letter names that mean something in the language
WITH_DSOLVE = ("solve_ode", "solve_pde", "solve_eigenproblem", "potential")
START_SECONDS = 2  # processor time of an empty kernel, rounded up; not counted as solving time
HEADER = r"""
$AllowInternet = False;
SetAttributes[survey$tree, HoldAllComplete];
survey$tree[x_Integer] := ToString[x];
survey$tree[x_Rational] := "[\"Rational\"," <> ToString[Numerator[x]] <> "," <> ToString[Denominator[x]] <> "]";
survey$tree[x_Real] := "[\"Real\",\"" <> ToString[x, InputForm] <> "\"]";
survey$tree[x_Complex] := With[{a = Re[x], b = Im[x]}, "[\"Complex\"," <> survey$tree[a] <> "," <> survey$tree[b] <> "]"];
survey$tree[x_String] := "[\"String\"]";
survey$tree[x_Symbol] := "\"" <> SymbolName[Unevaluated[x]] <> "\"";
survey$tree[h_[a___]] := "[" <> StringRiffle[Prepend[List @@ (survey$tree /@ Hold[a]), survey$tree[h]], ","] <> "]";
survey$tree[x_] := "[\"Unknown\"]";
survey$text[x_] := StringReplace[ToString[x, InputForm, PageWidth -> Infinity, CharacterEncoding -> "ASCII"], {"\\" -> "\\\\", "\"" -> "\\\"", "\n" -> " "}];
$Messages = {};  (* not printed, but still listed in $MessageList *)
SetAttributes[survey$step, HoldRest];
survey$step[name_, body_] := Module[{start, answer, seconds, numbers, messages, said = Length[$MessageList]},
  WriteString["stdout", "\n@@{\"start\":\"" <> name <> "\"}\n"];
  start = TimeUsed[];
  answer = body;
  seconds = TimeUsed[] - start;
  messages = Union[ToString[#, InputForm] & /@ Drop[$MessageList, said]];
  numbers = answer /. q_Root /; NumericQ[q] :> With[{n = N[q, 300]}, n /; True];  (* long formulas in a root can cancel most of its digits *)
  numbers = numbers /. x : (_Real | _Complex) /; 60 < Precision[x] < Infinity :> With[{n = N[x, 45]}, n /; True];
  WriteString["stdout", "\n@@{\"name\":\"" <> name <> "\",\"used\":\"" <> survey$used <> "\",\"milliseconds\":" <> ToString[Round[1000 seconds]] <> ",\"text\":\"" <> survey$text[answer] <> "\",\"messages\":[" <> StringRiffle[("\"" <> # <> "\"") & /@ messages, ","] <> "],\"tree\":" <> With[{n = numbers}, survey$tree[n]] <> "}\n"];
  answer];
survey$used = "";
survey$solve[all_, unknowns_, domain___] := Module[{first, second, lost = False},
  survey$used = "";
  Check[first = Solve[all, unknowns, domain], lost = True, {Solve::ifun, Solve::nsmet, Solve::inex}];
  If[first === {{}}, survey$used = "Reduce"; Return[Reduce[all, unknowns, domain]]];  (* Solve's sign for a solution set with an interior *)
  If[Head[first] === List && ! lost, first,
    second = Solve[all, unknowns, domain, Method -> Reduce];
    If[Head[second] === List, survey$used = ", Method -> Reduce"; second, first]]];
""" + "\n".join(getattr(m, "HELP", "") for m in MODULES)


def program(given):
    for p in [given] if given else json.loads((Path(__file__).parent / "system.json").read_text())["program"]:
        if p and shutil.which(p):
            return shutil.which(p)
    sys.exit("The kernel was not found.")


class Job:
    def __init__(self, job):
        self.finished = []  # the finished parts of a step that has several
        p, way = job["problem"], job["way"]
        self.symbols = {**p["symbols"], **way.get("symbols", {})}
        self.options = {**p.get("options", {}), **way.get("options", {})}
        self.names, self.steps = Names(self.symbols, p.get("functions", [])), way["steps"]
        self.reader = Reader(self.names)
        self.assume = [self.w(x) for x in p.get("assume", [])]
        self.facts = {s: f for s, d in self.symbols.items() for f in [self.fact(s, d)] if f}
        self.style, self.asked = job.get("style", "usual"), {}
        if self.style != "usual" and not self.other_style():
            self.steps = []

    def w(self, e):
        return write(e, self.names, self.options.get("decimals") != "float")

    def fact(self, name, d):
        v, parts, sign = self.names.there[name], [], d.get("sign")
        if d["domain"] == "boolean":
            return ""
        if d["domain"] in ("integer", "natural"):
            parts.append(f"Element[{v}, Integers]")
        elif d["domain"] == "real" and sign not in ("positive", "negative", "nonnegative"):
            parts.append(f"Element[{v}, Reals]")
        if d["domain"] == "natural" and not sign:
            parts.append(f"{v} >= 0")
        if sign:
            parts.append(v + {"positive": " > 0", "negative": " < 0", "nonnegative": " >= 0", "nonzero": " != 0"}[sign])
        return " && ".join(parts)

    def other_style(self):
        """Would this style ask anything else than the usual one?"""
        dsolve = [s["operation"] in WITH_DSOLVE for s in self.steps]
        if self.style == "plain":
            return bool(self.facts or self.assume) and not all(dsolve)
        return any(self.with_option(s, self.call(s)) != self.call(s) for s in self.steps)

    def with_option(self, s, call):
        """The same call with the assumptions as its option. DSolve's are about parameters, so the variables are left out."""
        if s["operation"] == "decide" and s["claim"][0] == "eq" and not s.get("structural"):  # a claim about a formula can be refuted with numbers
            return f"If[PossibleZeroQ[{self.w(['subtract', *s['claim'][1:]])}], {call}, False]"
        if s["operation"] == "solve" and call.startswith("survey$solve["):  # by default, Solve leaves out solutions that need a condition on the parameters
            return f"{call[7:][0].upper()}{call[8:-1]}, MaxExtraConditions -> All]"
        outer = call.split("[")[0]
        if outer not in OWN_OPTION or not call.endswith("]") or "Assumptions ->" in call:
            return call
        depth = 0
        for k, c in enumerate(call):
            depth += (c == "[") - (c == "]")
            if c == "]" and not depth and k < len(call) - 1:
                return call  # more than this one function
        about = {*(s.get("variables") or s.get("coordinates") or [s.get("variable")])} if outer.startswith("DSolve") else {}
        facts = " && ".join([*(f for v, f in self.facts.items() if v not in about), *self.assume])
        singular = ", IncludeSingularSolutions -> True" if s["operation"] == "solve_ode" else ""  # the option for solutions that no constant gives
        return f"{call[:-1]}{singular}{f', Assumptions -> {facts}' if facts else ''}]" if singular or facts else call

    def readable(self, text):
        """Our safe names back to the ones of the problem, as far as the language allows them."""
        given = {}
        for safe, name in self.names.back.items():
            new = "".join(c for c in name if c.isascii() and c.isalnum()) or "x"
            if new in TAKEN or new[0].isupper() and len(new) > 1 and not new[1:].isdigit():
                new = new[0].lower() + new[1:]
            new = new if new[0].isalpha() else "x" + new
            while new in given.values():
                new += "1"
            given[safe] = new
        return re.sub(r"\b[vf]\d\d+\b", lambda m: given.get(m[0], m[0]), text)

    def call_of(self, name, used=""):
        """What was asked, for the reader."""
        call = re.sub(r"survey\$solve\[(.*)\]$", lambda m: f"Reduce[{m[1]}]" if used == "Reduce" else f"Solve[{m[1]}{used}]", self.asked[name], flags=re.S)
        if "survey$" in call:
            return None
        facts = [] if self.style != "usual" or call.startswith("DSolve") else [*self.facts.values(), *self.assume]
        return self.readable((f"$Assumptions = {' && '.join(facts)}; " if facts else "") + call)

    def script(self, last="Exit[]"):
        facts = [*self.facts.values(), *self.assume] if self.style == "usual" else []
        lines = [HEADER, f"$Assumptions = {' && '.join(facts) or 'True'};",
                 'WriteString["stdout", "@@{\\"version\\":\\"" <> ToString[NumberForm[$VersionNumber, {5, 1}]] <> "." <> ToString[$ReleaseNumber] <> "\\"}\\n"];']
        for s in self.steps:
            call = self.call(s)
            self.asked[s["name"]] = call = self.with_option(s, call) if self.style == "option" else call
            lines.append(f"result{s['name']} = survey$step[\"{s['name']}\", " + (f"Block[{{$Assumptions = True}}, {call}]" if s["operation"] in WITH_DSOLVE else call) + "];")
        return "\n".join([*lines, last])

    def call(self, s):
        """The call that the documentation recommends for this operation."""
        op = s["operation"]
        if call := area_files.first(STEPS["CALLS"].get(op, []), self, s):
            return call
        g = {k: self.w(v) for k, v in s.items() if k in ("of", "from", "to", "at", "claim")}
        x = self.names.there.get(s.get("variable"))
        if op == "integrate":
            return f"Integrate[{g['of']}, " + (f"{{{x}, {g['from']}, {g['to']}}}]" if "from" in s else f"{x}]")
        if op == "limit":
            return f"Limit[{g['of']}, {x} -> {g['to']}" + {"both": "", "left": ', Direction -> "FromBelow"', "right": ', Direction -> "FromAbove"'}[s.get("side", "both")] + "]"
        if op == "sum":
            return f"Sum[{g['of']}, {{{x}, {g['from']}, {g['to']}}}]"
        if op == "series":
            return f"Normal[Series[{g['of']}, {{{x}, {g['at']}, {s['order'] - 1}}}]]"
        if op == "differentiate":
            return f"D[{g['of']}, {{{x}, {s.get('order', 1)}}}]"
        if op == "substitute":
            return f"ReplaceAll[{g['of']}, {{{', '.join(f'{self.w(a)} -> {self.w(b)}' for a, b in s['replace'])}}}]"
        if op == "decide":
            return f"SameQ[{', '.join(self.w(c) for c in s['claim'][1:])}]" if s.get("structural") else f"FullSimplify[{g['claim']}]"
        plain = {"simplify": "FullSimplify[{}]", "trigsimp": "FullSimplify[{}]", "expand": "Refine[Expand[{}]]", "factor": "Refine[Factor[{}]]", "compute": "{}",
                 "determinant": "Det[{}]", "inverse": "Inverse[{}]", "eigenvalues": "Eigenvalues[{}]"}
        if op in plain:
            return plain[op].format(g["of"])
        if op not in ("solve", "solve_numerically", "solve_ode", "solve_pde"):
            raise NotImplementedError(op)
        equations = [self.w(c) for c in s["equations"][1:]]
        if op in ("solve_ode", "solve_pde"):
            equations += [self.w(c) for c in s.get("conditions", ["list"])[1:]]
            variables = [self.names.there[v] for v in s.get("variables") or [s["variable"]]]
            x = ", ".join(variables)
            for f, order, point, v in s.get("initial", []):
                name = self.names.there[f]
                equations.append(f"Equal[{f'Derivative[{order}][{name}]' if order else name}[{self.w(point)}], {self.w(v)}]")
            call = f"DSolve[{{{', '.join(equations)}}}, {{{', '.join(f'{self.names.there[f]}[{x}]' for f in s['functions'])}}}, {x if op == 'solve_ode' else f'{{{x}}}'}]"
            if "then_replace" in s:  # in the formulas that were found
                new = ", ".join(f"{self.w(a)} -> {self.w(b)}" for a, b in s["then_replace"])
                call += f" /. HoldPattern[u_ -> e_] :> (u -> (e /. {{{new}}}))"
            return call
        unknowns = s["unknowns"][1:]
        names = [self.names.there[u] for u in unknowns]
        if op == "solve_numerically":
            start = [self.w(v) for v in s["start"][1:]]
            return f"FindRoot[{{{', '.join(equations)}}}, {{{', '.join(f'{{{n}, {v}}}' for n, v in zip(names, start))}}}]"
        everything = " && ".join([*equations, *(self.facts[u] for u in unknowns if u in self.facts)])
        if inequality(s):
            return f"Reduce[{everything}, {{{', '.join(names)}}}, Reals]"
        domains = {d["domain"] for d in self.symbols.values()}
        domain = ", Reals" if domains <= {"real"} else ", Integers" if domains <= {"integer", "natural"} else ""
        return f"survey$solve[{everything}, {{{', '.join(names)}}}{domain}]"

    # ------------------------------------------------------------ answers

    def answer(self, s, out):
        tree, op, r = out["tree"], s["operation"], self.reader.read
        shown = self.readable(re.sub(r"^survey\$unchanged\[(.*)\]$", r"\1", out["text"], flags=re.S))[:2000]
        kind = tree[0] if isinstance(tree, list) else None
        if given := area_files.first(STEPS["ANSWERS"].get(op, []), self, s, out):
            return {"shown": shown, **given}
        unsolved = {"kind": "none", "why": f"unsolved: {shown[:200]}", "shown": shown}
        if op == "solve" and (inequality(s) or kind in ("Inequality", "And", "Or", "Less", "LessEqual", "Greater", "GreaterEqual")):
            return unsolved if kind == "Reduce" else {"kind": "solutions", "cases": [{"region": r(tree), "solutions": [], "complete": True}], "shown": shown}
        if op in ("solve", "solve_numerically"):
            if kind != "List":
                return unsolved
            case = {"solutions": [], "families": [], "complete": op == "solve"}
            for row in [tree] if op == "solve_numerically" else tree[1:]:
                self.row(row, s["unknowns"][1:], case)
            return {"kind": "solutions", "cases": [case], "shown": shown}
        if op in ("solve_ode", "solve_pde"):
            if kind == "Solve":
                return {"kind": "solutions", "cases": [{"solutions": [], "implicit": [r(tree[1])], "complete": True}], "shown": shown}
            if kind != "List":
                return unsolved
            solutions = []
            for row in tree[1:]:
                values = {self.names.back.get(rule[1][0]): r(rule[2]) for rule in row[1:] if rule[0] == "Rule"}
                if set(values) != set(s["functions"]):
                    return unsolved
                solutions.append(values)
            return {"kind": "solutions", "cases": [{"solutions": solutions, "complete": True}], "shown": shown}
        if op == "decide":
            return {"kind": "truth", "value": tree == "True", "shown": shown} if tree in ("True", "False") else {"kind": "none", "why": f"can't decide: {shown[:200]}", "shown": shown}
        if op == "eigenvalues" and kind == "List":
            return {"kind": "values", "values": [r(v) for v in tree[1:]], "shown": shown}
        if op == "limit" and tree == "Indeterminate":
            return {"kind": "none", "why": "the limit does not exist (Indeterminate)", "shown": shown}
        return {"kind": "value", "value": r(tree), "shown": shown}

    def row(self, row, unknowns, case):
        """One solution: values, its condition, and the parameters C[1], ... if it is a family."""
        values, parameters = {u: u for u in unknowns}, {}
        for rule in row[1:]:
            value, parts = rule[2], []
            if isinstance(value, list) and value[0] == "ConditionalExpression":
                value, condition = value[1], value[2]
                parts = condition[1:] if isinstance(condition, list) and condition[0] == "And" else [condition]
            rest = []
            for c in parts:
                if isinstance(c, list) and c[0] == "Element" and c[2] == "Integers":
                    members = c[1][1:] if isinstance(c[1], list) and c[1][0] == "Alternatives" else [c[1]]
                    constants = [m for m in members if isinstance(m, list) and m[0] == "C"]
                    parameters.update({self.reader.constant("C", m[1]): "integer" for m in constants})
                    members = [m for m in members if m not in constants]
                    if not members:
                        continue
                    c = ["Element", ["Alternatives", *members], "Integers"]
                rest.append(self.reader.read(c))
            for n in set(re.findall(r'\["C", (\d+)\]', json.dumps(value))):
                parameters.setdefault(self.reader.constant("C", int(n)), "any")
            v = self.reader.read(value)
            values[self.names.back[rule[1]]] = ["opaque", "guard", v, rest[0] if len(rest) == 1 else ["and", *rest]] if rest else v
        if parameters:
            case["families"].append({"element": values, "parameters": parameters})
        else:
            case["solutions"].append(values)


def inequality(step):
    return any(e[0] != "eq" for e in step["equations"][1:])


def record(out, work, steps, d):
    """One line of the kernel -> the answer so far"""
    if "version" in d:
        out["version"] = d["version"]
    elif "start" in d:
        out["at_step"] = d["start"]
    elif "finished" in d:
        work.finished.append(d["finished"])
    else:
        claims = {"claims": [f"warning: {m.removeprefix('HoldForm[').removesuffix(']')}" for m in d["messages"]]} if d["messages"] else {}
        call = work.call_of(d["name"], d["used"])
        out["steps"].append({"name": d["name"], **work.answer(steps[d["name"]], d), **claims, **({"call": call[:4000]} if call else {}), "seconds": d["milliseconds"] / 1000})


def broken_off(out, work, code):
    """After the kernel has ended too early: True if the finished parts of its last step are an answer."""
    step = work.steps[len(out["steps"])] if len(out["steps"]) < len(work.steps) else None
    for f in STEPS["BROKEN_OFF"].get(step["operation"], []) if step and code < 0 else []:
        ended, why = ("time", "processor time") if code in (-signal.SIGXCPU, -signal.SIGKILL) else ("crash", f"the kernel stopped with exit {code}")
        if len(work.finished) < len(step["sizes"]):
            out["steps"].append({"name": step["name"], **f(step, work.finished, ended, why)})
            out.pop("at_step", None)
            return len(out["steps"]) == len(work.steps)
    return False


def start(path, limit=None):
    return subprocess.Popen([program(os.environ.get("SURVEY_PROGRAM")), "-noprompt", "-noinit", *(["-script", str(path)] if path else [])], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL if path else subprocess.PIPE,
                            text=True, errors="replace", preexec_fn=(lambda: resource.setrlimit(resource.RLIMIT_CPU, (limit, limit + 1))) if limit else None)


NOT_STARTED = 75  # survey.py stores nothing then: the problem stays "not run yet"


def said(kernel):
    """The lines that a kernel writes, until it ends. A helper program that it started, such as a converter, can outlive it and keep
    its output open, so the end of the output isn't the sign to wait for."""
    place = kernel.stdout.fileno()
    while True:
        while b"\n" in (text := getattr(kernel, "unread", b"")):
            line, kernel.unread = text.split(b"\n", 1)
            yield line.decode(errors="replace") + "\n"
        if select.select([place], [], [], 0.2)[0]:
            new = os.read(place, 1 << 16)
            if not new:
                return
            kernel.unread = text + new
        elif kernel.poll() is not None:
            return


def patiently(path, limit=None):
    """Starts a kernel and returns it with its first line of ours. The license allows only a few kernels at a time: one that ends
    before its first line never started, which says nothing about a problem, so we wait and try again."""
    for _ in range(600):  # often, because another run takes a free license at once
        kernel = start(path, limit)
        if not path:
            try:
                kernel.stdin.write('WriteString["stdout", "\\n@@ready\\n"];\n')
                kernel.stdin.flush()
            except BrokenPipeError:  # it ended at once, without a license
                pass
        for line in said(kernel):
            if line.startswith("@@"):
                print("@@started", file=sys.stderr, flush=True)
                return kernel, line
        kernel.wait()
        print("@@waiting", file=sys.stderr, flush=True)  # survey.py doesn't count this time
        time.sleep(2)
    sys.exit(NOT_STARTED)


def series():
    """One kernel for several jobs, one per line of input. survey.py watches the limits of each. Between two jobs, every symbol
    that isn't the system's own is removed, and the caches are cleared."""
    with tempfile.TemporaryDirectory() as folder:
        (kernel, _), path = patiently(None), Path(folder) / "job.wl"
        say = lambda text: (kernel.stdin.write(text + "\n"), kernel.stdin.flush())
        print(json.dumps({"steps": []}), flush=True)
        for line in sys.stdin:
            out = {"steps": []}
            work = Job(json.loads(line))
            try:
                script = work.script(last='WriteString["stdout", "\\n@@ready\\n"];')
            except (NotImplementedError, area_files.NotOffered) as error:
                out["steps"].append({"name": work.steps[-1]["name"], "kind": "none", "why": area_files.why_none(error), "seconds": 0})
                print(json.dumps(out), flush=True)
                continue
            path.write_text(script)
            say('Quiet[Unprotect["Global`*"]; ClearAll["Global`*"]; Remove["Global`*"]]; ClearSystemCache[]; $Assumptions = True;')
            say(f'Get["{path}"];')
            steps = {s["name"]: s for s in work.steps}
            for answer in said(kernel):
                if answer.startswith("@@ready"):
                    break
                if answer.startswith("@@"):
                    record(out, work, steps, json.loads(answer[2:]))
                    if len(out["steps"]) < len(work.steps):
                        print(json.dumps({"at_step": "", **out}), flush=True)
            else:
                code = kernel.wait()
                if not broken_off(out, work, code):
                    sys.exit(f"the kernel stopped with exit {code}")
                kernel, _ = patiently(None)
            out.pop("at_step", None)
            print(json.dumps(out), flush=True)
        say("Exit[]")


def main():
    if sys.argv[1:] == ["series"]:
        return series()
    job = json.load(sys.stdin)
    work, out = Job(job), {"steps": []}
    limit = job["cpu_seconds"] + START_SECONDS
    show = lambda: print(json.dumps(out), flush=True)
    try:
        script = work.script()
    except (NotImplementedError, area_files.NotOffered) as error:
        out["steps"].append({"name": work.steps[-1]["name"], "kind": "none", "why": area_files.why_none(error), "seconds": 0})
        return show()
    if not work.steps:  # nothing else to ask in this style
        return show()
    steps = {s["name"]: s for s in work.steps}
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "job.wl"
        path.write_text(script)
        kernel, first = patiently(path, limit)
        for line in itertools.chain([first], said(kernel)):
            if line.startswith("@@"):
                record(out, work, steps, json.loads(line[2:]))
                if "at_step" in out:
                    show()
        code = kernel.wait()
    if len(out["steps"]) == len(work.steps) or broken_off(out, work, code):
        out.pop("at_step", None)
        return show()
    if code in (-signal.SIGXCPU, -signal.SIGKILL):  # the same end as for a system in this process
        os.kill(os.getpid(), signal.SIGXCPU)
    sys.exit(f"the kernel stopped with exit {code}")


if __name__ == "__main__":
    main()

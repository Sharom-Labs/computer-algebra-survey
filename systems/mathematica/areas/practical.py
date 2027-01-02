"""Practical features with Mathematica: digits, fast functions, generated code, plots, and interrupts.

Digits: N[x, n], with as many digits as its precision says. Functions: Compile with the attribute Listable. C: CForm with the header
mdefs.h that comes with the system, or, where that header lacks a function, CCodeStringGenerate with the system's runtime library.
Fortran: FortranForm. Plots: the lines of Plot with its default options. Interrupts: TimeConstrained, since a script has no keyboard.
"""
import json
import os
import re
import shutil
import sys
from pathlib import Path

from area_files import NotOffered
from code_sandbox import run_code
from convert import write
from described import described
from session import AFTER, AT_ONCE, level
from sized_steps import sized

sys.set_int_max_str_digits(0)
# Answers of these operations are one string that holds JSON.
HELP = r"""
survey$string[x_] := "\"" <> StringReplace[x, {"\\" -> "\\\\", "\"" -> "\\\"", "\n" -> "\\n", "\t" -> " "}] <> "\"";
survey$digits[x_Integer] := ToString[x];
survey$digits[x_Real] := If[x == 0 || Precision[x] < 1, "0", Module[{d = RealDigits[x, 10, Round[Precision[x]]]}, If[x < 0, "-", ""] <> "0." <> StringJoin[ToString /@ d[[1]]] <> "e" <> ToString[d[[2]]]]];
survey$digits[x_Complex] := survey$digits[Re[x]] /; Im[x] == 0;
survey$digits[x_] := "not a number: " <> StringTake[ToString[x, InputForm], UpTo[100]];
survey$number[x_Real | x_Integer | x_Rational] := StringReplace[ToString[N[x], InputForm], {"*^" -> "e", RegularExpression["`[0-9.]*"] -> ""}];
survey$number[x_Complex] := survey$number[Re[x]] <> "," <> survey$number[Im[x]];
survey$number[Infinity] := "inf"; survey$number[-Infinity] := "-inf"; survey$number[DirectedInfinity[1]] := "inf"; survey$number[DirectedInfinity[-1]] := "-inf";
survey$number[Indeterminate | Undefined | ComplexInfinity | Overflow[]] := "nan"; survey$number[Underflow[]] := "0";
survey$number[x_] := "error: " <> StringTake[ToString[x, InputForm], UpTo[80]];
survey$list[x_List] := "[" <> StringRiffle[x, ","] <> "]";
survey$strings[x_List] := survey$list[survey$string /@ x];
survey$object[x__] := "{" <> StringRiffle[("\"" <> #[[1]] <> "\":" <> #[[2]]) & /@ {x}, ","] <> "}";
survey$both[text_, x_] := survey$list[{survey$string[text], With[{y = x}, survey$tree[y]]}];
survey$pair[{a_, b_}] := "[" <> survey$number[a] <> "," <> survey$number[b] <> "]";
"""
C_NAMES = {"Power", "Sqrt", "Abs", "Exp", "Log", "Sin", "Cos", "Tan", "ArcSin", "ArcCos", "ArcTan", "Sinh", "Cosh", "Tanh", "E", "Pi"}  # what mdefs.h defines
MAIN = sys.modules["__main__"]  # the adapter


def plain(out):
    """The JSON inside the string that is the result."""
    try:
        text = re.sub(r"\\:([0-9a-f]{4})", r"\\u\1", out["text"])
        text = json.loads(re.sub(r"\\(?=\[)", "", text), strict=False)
    except ValueError:
        return None
    for read in (text, re.sub(r"(?<=\d)\.(?=[,\]}eE])", ".0", text)):  # a number like 1. is written without the 0 that JSON wants
        try:
            return json.loads(read, strict=False)
        except ValueError:
            pass


def nothing(out):
    return {"kind": "none", "why": f"no answer: {out['text'][:150]}"}


def evaluate(job, step):
    return "survey$strings[{" + ", ".join(f"survey$digits[N[{job.w(step['of'])}, {n}]]" for n in step["digits"]) + "}]"


def evaluated(job, step, out):
    got = plain(out)
    return described({"kind": "digits", "results": [{"asked": n, "why": t} if t.startswith("not") else {"asked": n, "text": t} for n, t in zip(step["digits"], got)]}) if got else nothing(out)


def compile_function(job, step):
    names = [job.names.there[v] for v in step["variables"]]
    number = lambda c: "SetPrecision[" + f"{float(c):.17e}".replace("e", "*^").replace("^+", "^") + ", MachinePrecision]"
    points = ", ".join("{" + ", ".join(map(number, p)) + "}" for p in step["points"])
    return (f"With[{{f = Compile[{{{', '.join(f'{{{n}, _Real}}' for n in names)}}}, Evaluate[{job.w(step['of'])}], RuntimeAttributes -> {{Listable}}], p = {{{points}}}}},\n"
            " With[{one = survey$number[f @@ #] & /@ p, all = f @@ Transpose[p]},\n"
            '  survey$object[{"scalar", survey$strings[one]}, {"shape", If[ListQ[all], "[" <> ToString[Length[all]] <> "]", "[]"]}, {"array", survey$strings[survey$number /@ Flatten[{all}]]}]]]')


def compiled(job, step, out):
    got = plain(out)
    return described({"kind": "numbers", **got}) if got else nothing(out)


def generate_code(job, step):
    if step["language"] not in ("C", "Fortran"):
        raise NotOffered(f"code in {step['language']}", "the formats of FunctionCompileExportString, and CForm and FortranForm: https://reference.wolfram.com/language/ref/FunctionCompileExportString.html")
    e = write(step["of"], job.names, False)
    arguments = ", ".join(f"{{{job.names.there[v]}, _Real}}" for v in step["variables"])
    form, width = ("CForm", "Infinity") if step["language"] == "C" else ("FortranForm", "100")
    return (f"(Needs[\"CCodeGenerator`\"]; With[{{e = {e}}}, survey$object[{{\"text\", survey$string[ToString[{form}[e], PageWidth -> {width}]]}}, "
            + (f'{{"c", survey$string[ToString[Quiet[CCodeGenerator`CCodeStringGenerate[Compile[{{{arguments}}}, Evaluate[e]], "surveyf"]]]]}}' if step["language"] == "C" else '{"c", "null"}') + "]])")


def generated(job, step, out):
    got = plain(out)
    if not got:
        return nothing(out)
    run = lambda code, *more: described({"kind": "code", "language": step["language"], "code": code, "ran": run_code(step["language"], code, step["variables"], step["points"], *more)})
    back = lambda t: re.sub(r"\bv\d\d+\b", lambda m: job.names.back[m[0]], t)
    if step["language"] == "Fortran":
        lines = [re.sub(r"^[->]  +", "", x.strip()) for x in got["text"].split("\n") if x.strip() not in ("", "-", ">")]  # "-" or ">" marks the next line in the old fixed form
        return run(" &\n      ".join(map(back, lines)))
    root = Path(shutil.which(MAIN.program(os.environ.get("SURVEY_PROGRAM")))).resolve().parents[1]
    folder = next(iter(root.glob("**/SystemFiles/IncludeFiles/C/mdefs.h"))).parents[2]
    include = f"{folder}/IncludeFiles/C"
    if set(re.findall(r"\b([A-Za-z]\w*)\(", got["text"])) <= C_NAMES:
        return run(back(got["text"]), "expression", '#include "mdefs.h"\n', [f"-I{include}"], [include])
    if "MainEvaluate" in got["c"] or "evaluateFunctionExpression" in got["c"] or "Initialize_surveyf" not in got["c"]:
        return {"kind": "none", "why": "not supported yet: neither CForm with its header nor Compile can write all of it as C"}
    machine = "MacOSX-ARM64" if os.uname().machine == "arm64" else "MacOSX-x86-64" if sys.platform == "darwin" else "Linux-x86-64"
    kind = "mint" if re.search(r"mint \*Res", got["c"]) else "mreal"
    names = ", ".join(step["variables"])
    frame = f"""
static WolframLibraryData survey_data;
static double f({', '.join('double ' + v for v in step['variables'])}) {{
  {kind} r = 0;
  if (!survey_data) {{ survey_data = WolframLibraryData_new(WolframLibraryVersion); Initialize_surveyf(survey_data); }}
  return surveyf(survey_data, {names}, &r) ? NAN : r;
}}
"""
    library = f"{folder}/Libraries/{machine}/libWolframRTL_Static_Minimal.a"
    return run(got["c"].replace('#include "surveyf.h"', "") + frame, "function", "", [f"-I{include}", library, "-lc++", "-lpthread", "-lm"], [include, library])


def plot(job, step):
    x = job.names.there[step["variable"]]
    return (f"With[{{g = Normal[Plot[{job.w(step['of'])}, {{{x}, {job.w(step['from'])}, {job.w(step['to'])}}}]]}},\n"
            ' survey$object[{"lines", survey$list[survey$list[survey$pair /@ #] & /@ Flatten[If[MatrixQ[#, NumericQ], {#}, #] & /@ Cases[g, Line[a_] :> a, Infinity], 1]]},\n'
            '  {"points", survey$list[survey$pair /@ Flatten[If[MatrixQ[#, NumericQ], #, {#}] & /@ Cases[g, Point[a_] :> a, Infinity], 1]]}]]')


def plotted(job, step, out):
    got = plain(out)
    short = lambda p: [float(f"{c:.12g}") for c in p]
    return described({"kind": "plot", "lines": [list(map(short, a)) for a in got["lines"]], "points": list(map(short, got["points"]))}) if got else nothing(out)


def interrupt(job, step):
    """The first size that isn't finished after 3 s is stopped three times; then the same session answers."""
    used = "ToString[Round[MemoryInUse[]/10^6]]"
    text = f"Module[{{survey$size = 0, survey$runs = {{}}, survey$memory}},\n{''.join(f'result{s['name']} = {job.call(s)};' for s in step['before'])}\nsurvey$memory = {{{used}}};\n"
    for n in step["sizes"]:
        text += (f"If[survey$size === 0, Do[With[{{t = TimeUsed[]}}, If[TimeConstrained[survey$long = {job.call(sized(step, n))}; 1, {AFTER}, $Aborted] === $Aborted,\n"
                 f" survey$size = {n}; AppendTo[survey$runs, ToString[Round[100 (TimeUsed[] - t)]]]; AppendTo[survey$memory, {used}], If[survey$runs === {{}}, Break[]]]], {{3}}]];\n")
    answers = []
    for k, s in enumerate(step["then"]):
        text += f"survey$a{k} = {job.call(s)};\n"
        answers.append(f"survey$both[ToString[survey$a{k}, InputForm], survey$a{k}]")
    return text + f'survey$object[{{"size", ToString[survey$size]}}, {{"runs", survey$list[survey$runs]}}, {{"memory", survey$list[survey$memory]}}, {{"then", survey$list[{{{", ".join(answers)}}}]}}]]'


def interrupted(job, step, out):
    got = plain(out)
    if not got:
        return nothing(out)
    if not got["size"]:
        return described({"kind": "interrupt", "how": "none", "reaction": "finished", "session": "alive", "then": [], "memory": "not measured"})
    late = max(got["runs"]) / 100 - AFTER
    then = []
    for s, (text, tree) in zip(step["then"], got["then"]):
        a = job.answer(s, {"text": text, "tree": tree, "messages": []})
        a.pop("shown", None)
        then.append(a)
    return described({"kind": "interrupt", "how": "TimeConstrained", "reaction": "at once" if late < AT_ONCE else "seconds", "session": "alive", "then": then, "memory": level(got["memory"]), "size": got["size"]})


def prove(job, step):
    raise NotImplementedError("proofs for an independent proof checker")


def list_permutations(job, step):
    return f"Count[Permutations[Range[{job.w(step['of'])}]], {{1, ___}}]"


CALLS = {f.__name__: f for f in (evaluate, compile_function, generate_code, plot, interrupt, prove, list_permutations)}
ANSWERS = {"evaluate": evaluated, "compile_function": compiled, "generate_code": generated, "plot": plotted, "interrupt": interrupted}

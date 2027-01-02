"""Large expressions, saved files, and units with Mathematica.

Sizes: one after the other in one kernel, each with what is left of the time; each finished size is written out at once, in case the next one ends the kernel. Saving: Put, and Get in a second kernel. Units: Quantity and UnitConvert.
Processes: ParallelMap with subkernels. Not written yet: threads, and the steps that Wolfram|Alpha gives over the internet.
"""
import json
import re
import sys
import tempfile
from pathlib import Path

from described import described
from sized_steps import put

MAIN = sys.modules["__main__"]  # the adapter
TOGETHER = 55  # seconds of processor time for all sizes of one problem together
UNITS = {"meter": "Meters", "second": "Seconds", "kilogram": "Kilograms", "gram": "Grams", "ampere": "Amperes", "kelvin": "Kelvins", "foot": "Feet", "inch": "Inches", "mile": "Miles", "hour": "Hours", "minute": "Minutes", "liter": "Liters",
         "newton": "Newtons", "joule": "Joules", "watt": "Watts", "pascal": "Pascals", "bar": "Bars", "volt": "Volts", "coulomb": "Coulombs", "hertz": "Hertz", "byte": "Bytes", "bit": "Bits", "electronvolt": "Electronvolts", "radian": "Radians",
         "degree_celsius": "DegreesCelsius", "degree_fahrenheit": "DegreesFahrenheit", "degree_celsius_difference": "DegreesCelsiusDifference", "degree_fahrenheit_difference": "DegreesFahrenheitDifference",
         "speed_of_light": "SpeedOfLight", "elementary_charge": "ElementaryCharge", "boltzmann_constant": "BoltzmannConstant", "one": "DimensionlessUnit"}


def plain(out):
    """The JSON inside the string that is the result."""
    try:
        text = re.sub(r"\\:([0-9a-f]{4})", r"\\u\1", out["text"])
        return json.loads(json.loads(re.sub(r"\\(?=\[)", "", text), strict=False), strict=False)
    except ValueError:
        return None


def nothing(out):
    return {"kind": "none", "why": f"no answer: {out['text'][:150]}"}


# ---------------------------------------------------------------- units

def unit(e):
    if isinstance(e, str):
        if e in UNITS:
            return f'"{UNITS[e]}"'
        prefix = next(p for p in ("kilo", "mega", "giga", "centi", "milli", "micro", "nano", "pico") if e.startswith(p))
        return f'"{prefix.capitalize()}{UNITS[e[len(prefix):]].lower()}"'
    if isinstance(e, int):
        return str(e)
    if e[0] == "power":
        return f"({unit(e[1])})^({unit(e[2])})"
    return "(" + {"multiply": "*", "divide": "/"}[e[0]].join(map(unit, e[1:])) + ")"


def calculate_units(job, step):
    held = []

    def quantities(e):
        if isinstance(e, list) and e[0] == "quantity":
            held.append(f"Quantity[{job.w(e[1])}, {unit(e[2])}]")
            job.names.there.setdefault(f"zz{len(held)}", f"zz{len(held)}")
            return f"zz{len(held)}"
        return [e[0], *map(quantities, e[1:])] if isinstance(e, list) and e[0] not in ("const", "decimal") else e
    tree = quantities(step["of"])
    e = re.sub(r"\bzz(\d+)\b", lambda m: f"({held[int(m[1]) - 1]})", job.w(tree))
    wanted = unit(step["in"]) if step.get("in", "one") != "one" else None
    convert = f"UnitConvert[e, {wanted}]" if wanted else "UnitConvert[e]" if "in" in step else "e"
    same = f"! QuantityQ[r] || QuantityUnit[r] === QuantityUnit[Quantity[1, {wanted}]] || TrueQ[UnitConvert[Quantity[1, QuantityUnit[r]], {wanted}] == Quantity[1, {wanted}]]" if wanted else "! QuantityQ[r]"
    return (f"Module[{{e, r, before = Length[$MessageList], said}}, e = {e}; r = {convert}; said = ToString[Drop[$MessageList, before]];\n"
            f' survey$object[{{"text", survey$string[ToString[r, InputForm]]}}, {{"failed", If[r === $Failed || ! FreeQ[r, Quantity[_, _] + _], "true", "false"]}}, {{"messages", survey$string[said]}},\n'
            f'  {{"same", If[{same}, "true", "false"]}}, {{"magnitude", With[{{y = If[QuantityQ[r], QuantityMagnitude[r], r]}}, survey$tree[y]]}}]]')


def calculated(job, step, out):
    got = plain(out)
    if not got:
        return nothing(out)
    if "::" in got["messages"]:
        return described({"kind": "refused", "why": got["messages"][:200]})
    if got["failed"] or not got["same"] or "in" not in step:
        return described({"kind": "left", "text": got["text"][:200]})
    return {**described({"kind": "quantity", "value": job.reader.read(got["magnitude"]), "unit": step["in"]}), "shown": got["text"][:2000]}


# ---------------------------------------------------------------- large expressions

def make(job, build, n):
    """The expression of size n."""
    for letter in ("k", "z", "p", "q"):
        job.names.there[letter] = f"survey${letter}"
    w = job.w
    if "sum" in build:
        return f"Total[Table[{w(build['sum'])}, {{survey$k, 1, {n}}}]]"
    if "fold" in build:
        return f"Fold[Function[{{survey$z, survey$k}}, {w(build['fold'])}], {w(build['start'])}, Range[{n}]]"
    if "nest" in build:
        return f"Nest[Function[survey$z, {w(build['nest'])}], {w(build['start'])}, {n}]"
    if "matrix" in build:
        return f"Table[{w(build['matrix'])}, {{survey$p, 1, {n}}}, {{survey$q, 1, {n}}}]"
    if "text" in build:
        return f'ToExpression[StringRiffle[Table[StringReplace["{w(build["text"])}", "survey$k" -> ToString[survey$i]], {{survey$i, 1, {n}}}], " + "]]'
    if "letters" in build:
        return f"Sum[survey$k*Symbol[\"v\" <> ToString[survey$k]], {{survey$k, 1, {n}}}]"
    return w(put(build["of"], "n", n))


def one_size(job, step, n):
    then, probe, x = step.get("then"), step["probe"], lambda v: job.names.there[v]
    text = f"survey$e = {make(job, step['build'], n)}; "
    if then:
        text += "survey$e = " + {"expand": lambda: "Expand[survey$e]", "determinant": lambda: "Det[survey$e]", "differentiate": lambda: f"D[survey$e, {x(then['variable'])}]",
                                 "integrate": lambda: f"Integrate[survey$e, {{{x(then['variable'])}, {job.w(then['from'])}, {job.w(then['to'])}}}]", "matrix_power": lambda: f"MatrixPower[survey$e, {then['power']}]",
                                 "coefficient": lambda: f"Coefficient[survey$e, {'*'.join(f'{x(v)}^{k}' for v, k in then['powers'].items())}]"}[then["operation"]]() + "; "
    if probe["kind"] == "terms":
        return text + "ToString[Length[survey$e]]"
    if probe["kind"] == "digits":
        return text + f"survey$digits[N[survey$e[[{probe['entry'][0]}, {probe['entry'][1]}]], {probe['digits']}]]"
    if "at" in probe:
        text += "survey$e = survey$e /. " + ('s_Symbol :> 1 /; StringStartsQ[SymbolName[s], "v"]' if "*" in probe["at"] else "{" + ", ".join(f"{x(v)} -> {k}" for v, k in probe["at"].items()) + "}") + "; "
    m = probe["modulo"]
    return text + f"survey$e = Together[survey$e]; ToString[Mod[Numerator[survey$e] PowerMod[Denominator[survey$e], -1, {m}], {m}]]"


def grow(job, step):
    text = "Module[{survey$left = True, survey$out = {}, survey$a, survey$from = TimeUsed[], survey$e},\n"
    for n in step["sizes"]:
        text += (f'If[survey$left, survey$a = Check[MemoryConstrained[TimeConstrained[{one_size(job, step, n)}, Max[0.1, {TOGETHER} - TimeUsed[] + survey$from], "time"], 3 10^9, "memory"], "message"];\n'
                 f' If[! StringQ[survey$a], survey$a = "message"]; WriteString["stdout", "@@{{\\"finished\\":[{n}," <> survey$string[survey$a] <> "]}}\\n"]; AppendTo[survey$out, "[{n}," <> survey$string[survey$a] <> "]"]; survey$left = StringMatchQ[survey$a, RegularExpression["-?[0-9.]+(e-?[0-9]+)?"]]];\n')
    return text + "survey$list[survey$out]]"


def grew(job, step, out):
    got = plain(out)
    return described({"kind": "sizes", "results": sizes(got)}) if got else nothing(out)


def broken_off(step, finished, ended, why):
    """The kernel ended during one size: the sizes before it count, and this one gets the reason, as with the other systems."""
    return described({"kind": "sizes", "results": [*sizes(finished), {"size": step["sizes"][len(finished)], "ended": ended, "why": why}]})


def sizes(got):
    results = []
    for n, a in got:
        results.append({"size": n, "answer": a} if re.fullmatch(r"-?[\d.]+(e-?\d+)?", a) else {"size": n, "ended": a if a in ("time", "memory") else "clean error", "why": a if a != "message" else "a message instead of an answer"})
    return results


# ---------------------------------------------------------------- saved files

def save(job, step):
    """The first kernel writes the file; `opened` starts a second one."""
    job.folder = tempfile.TemporaryDirectory()
    if "first" in step:
        f = step["first"]
        e = f"N[{job.w(f['of'])}, {f['digits'][0]}]" if f["operation"] == "evaluate" else job.call(f)
    else:
        e = make(job, step["grow"]["build"], step["grow"]["size"]) if "grow" in step else job.w(step["of"])
    return f'With[{{y = {e}}}, Put[y, "{job.folder.name}/saved.m"]; survey$list[{{survey$tree[y]}}]]'


def opened(job, step, out):
    got, file, mark = plain(out), Path(job.folder.name) / "saved.m", Path(job.folder.name) / "mark"
    if not got or not file.exists():
        return nothing(out)
    data = file.read_text()
    if step.get("damaged") == "cut":
        file.write_text(data[:len(data) // 2])
    elif step.get("damaged") == "changed":
        file.write_text(data.replace("7", "5", 1))
    elif step.get("runs_code"):
        file.write_text(f'Run["touch {mark}"]; 1\n')
    job.names.there["saved"] = "survey$e"
    swap = lambda e: "saved" if e == ["ref", "saved"] else [e[0], *map(swap, e[1:])] if isinstance(e, list) and e[0] not in ("const", "decimal") else e
    then = [{**s, **({"of": swap(s["of"])} if "of" in s else {})} for s in step["then"]]
    asked = [f'survey$a = {job.call(s)}; WriteString["stdout", "\\n@@", survey$object[{{"then", survey$both[ToString[survey$a, InputForm], survey$a]}}], "\\n"];' for s in then]
    # $Assumptions isn't part of the file, and the new session isn't told
    script = Path(job.folder.name) / "open.wl"
    script.write_text("\n".join([MAIN.HEADER, 'WriteString["stdout", "@@{}\\n"];', f'survey$e = Get["{file}"];',
                                 'WriteString["stdout", "\\n@@", survey$object[{"messages", survey$string[ToString[$MessageList]]}, {"tree", With[{y = survey$e}, survey$tree[y]]}], "\\n"];', *asked, "Exit[]"]))
    kernel, _ = MAIN.patiently(script, 60)
    lines = [json.loads(x[2:], strict=False) for x in MAIN.said(kernel) if x.startswith("@@{\"")]
    code = kernel.wait()
    first = next((d for d in lines if "tree" in d), None)
    error = f"no answer, exit {code}" if not first else first["messages"] if "::" in first["messages"] or first["tree"] == "$Failed" else None
    answers = []
    for s, d in zip(then, [d["then"] for d in lines if "then" in d]):
        a = job.answer(s, {"text": d[0], "tree": d[1], "messages": []})
        a.pop("shown", None)
        answers.append(a)
    return described({"kind": "saved", "format": "Put", "error": error, "before": job.reader.read(got[0]), "after": None if error or step.get("runs_code") else job.reader.read(first["tree"]),
                      "then": [] if error else answers, "ran_code": mark.exists() if step.get("runs_code") else None, "says_safe": False})


# ---------------------------------------------------------------- several at once, and steps

def jobs(step):
    out = []
    for j in step["jobs"]:
        alone = {k: v for k, v in j.items() if k != "for"}
        out += [{k: put(v, "n", n) for k, v in alone.items()} for n in j["for"]] if "for" in j else [alone]
    return out


def parallel(job, step):
    """ParallelMap with subkernels, or one question after the other for what the system does by itself."""
    if step["how"] == "threads":
        raise NotImplementedError("threads in one session")
    questions = ", ".join(f"Hold[{job.call(s)}]" for s in jobs(step))
    several = step["how"] == "processes"
    return (f"Module[{{start = AbsoluteTime[], used = TimeUsed[], all, wall}},\n" + (f" LaunchKernels[{step['workers']}]; DistributeDefinitions[$Assumptions];\n" if several else "")
            + f" all = Table[{'ParallelMap' if several else 'Map'}[ReleaseHold, {{{questions}}}], {{{step['rounds']}}}];\n wall = AbsoluteTime[] - start;\n"
            + f' survey$object[{{"cores", survey$string[If[wall < 0.5 || {"True" if several else "False"}, "not measured", If[TimeUsed[] - used > 1.5 wall, "yes", "no"]]]}},\n'
            + '  {"answers", survey$list[Function[round, survey$list[Function[x, survey$both[ToString[x, InputForm], x]] /@ round]] /@ all]}]]')


def paralleled(job, step, out):
    got = plain(out)
    if not got:
        return nothing(out)
    rounds = []
    for given in got["answers"]:
        rounds.append([])
        for s, (text, tree) in zip(jobs(step), given):
            a = job.answer(s, {"text": text, "tree": tree, "messages": []})
            a.pop("shown", None)
            rounds[-1].append(a)
    return described({"kind": "parallel", "how": step["how"], "workers": step["workers"], "ended": False, "answers": rounds if len(rounds) > 1 else rounds[0], "several_cores": got["cores"]})


def show_steps(job, step):
    raise NotImplementedError("steps, which Wolfram|Alpha gives over the internet")


CALLS = {f.__name__: f for f in (calculate_units, grow, save, parallel, show_steps)}
BROKEN_OFF = {"grow": broken_off}
ANSWERS = {"parallel": paralleled, "calculate_units": calculated, "grow": grew, "save": opened}

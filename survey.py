#!/usr/bin/env python3
"""The one command of the survey (Python 3.11 or later, macOS or Linux).

    python3 survey.py run bela             run one system on every problem, check the answers, and store the results
    python3 survey.py run bela --only 2.2.3 
    python3 survey.py run verin --python PATH   use an interpreter that already has the system
    python3 survey.py judge                judge the stored answers again, as far as the checker, the record, or the answer changed
    python3 survey.py doubts               answers that failed their check and need a look, in groups by likely cause
    python3 survey.py settle               for problems without a known answer: take what independent systems agree on
python3 survey.py confirm maxima "2178 direct" 2177 2180    these have the same cause as the one that was repeated by hand
    python3 survey.py page                 write both pages in site/ from the stored results; needs nothing installed
    python3 survey.py check                check the records, the checker, and the results; --all also tests what passed before
    python3 survey.py draft FILE ...       try records that have no id yet
    python3 survey.py hash                 the hash over problems, schema, checker, and rules
"""
import argparse
import atexit
import datetime
import functools
import hashlib
import inspect
import json
import os
import platform
import select
import signal
import subprocess
import sys
import tempfile
import time
import venv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "systems/shared"))
from processes import group_usage

ENVIRONMENTS = ROOT / ".environments"
IN_PART = ("right", "as asked", "partly answered", "results missing", "condition dropped", "not simplified")
WALL_SECONDS, MEMORY_KB = 1500, 3_500_000
SURVEY = json.loads((ROOT / "survey.json").read_text())
EDITION = SURVEY["edition"] + ("-draft" if SURVEY["status"] == "draft" else "")
RESULTS = ROOT / "results" / EDITION
CACHE = ROOT / ".cache"  # what passed already; see tests/remembered.py


def environment(name, requirements):
    """A virtual environment with exactly these requirements; made at the first use."""
    place = ENVIRONMENTS / name
    python, stamp = place / "bin/python", place / "installed.txt"
    if not stamp.exists() or stamp.read_text() != requirements.read_text():
        print(f"installing {name}", file=sys.stderr)
        venv.create(place, with_pip=True, clear=True)
        subprocess.run([python, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", requirements], check=True)
        stamp.write_text(requirements.read_text())
    return str(python)


def files_hash(paths):
    """One hash over the names and contents of files."""
    total = hashlib.sha256()
    for p in sorted(paths, key=lambda p: p.relative_to(ROOT).as_posix()):
        total.update(f"{p.relative_to(ROOT).as_posix()} {hashlib.sha256(p.read_bytes()).hexdigest()}\n".encode())
    return total.hexdigest()


@functools.cache
def edition_hash():
    return files_hash([ROOT / "RULES.md", *ROOT.glob("problems/**/*.json"), *ROOT.glob("schema/**/*.json"), *ROOT.glob("checker/**/*.py"), ROOT / "checker/requirements.txt"])


def processor_seconds(problem):
    """60, but less for the many problems that programs converted (survey.json)."""
    limits = SURVEY["processor_seconds"]
    return limits["converted_by_program"] if problem["id"] >= SURVEY["converted_by_program_from"] and sections()["topics"][problem["topic"]]["group"] != "Practical features" else limits["chosen"]


def job_for(problem, way):
    """What an adapter gets: the question, and nothing of the check or the expected answer."""
    return {"problem": {k: problem[k] for k in ("symbols", "functions", "assume", "options")}, "way": {k: way[k] for k in ("steps", "symbols", "options") if k in way}, "cpu_seconds": processor_seconds(problem)}


def job_hash(job):
    """Stored answers belong to exactly this question; labels, checks, and rules can change without a new run."""
    return hashlib.sha256(json.dumps(job, sort_keys=True).encode()).hexdigest()[:16]


def system_info(system):
    return json.loads((ROOT / "systems" / system / "system.json").read_text())


@functools.cache
def sections():
    return json.loads((ROOT / "schema/sections.json").read_text())


def number(problem):
    """What people see: area.topic.problem"""
    return f"{sections()['topics'][problem['topic']]['number']}.{problem['id']}"


def problems(withdrawn=False):
    """A withdrawn problem keeps its file, and takes no part in anything else."""
    everything = (json.loads(p.read_text()) for p in ROOT.glob("problems/*/*.json"))
    return sorted((p for p in everything if withdrawn or "until" not in p), key=lambda p: p["id"])


def stored_runs():
    """One folder per system and version: run.json says what ran, and there is one file of results per topic."""
    return sorted(p.parent for p in RESULTS.glob("*/run.json"))


def load(folder, topics=None):
    return {**json.loads((folder / "run.json").read_text()), "results": sorted((r for p in folder.glob("*.json") if p.name != "run.json" and (not topics or p.stem in topics) for r in json.loads(p.read_text())), key=lambda r: (r["id"], r["way"]))}


def operations():
    """What may be asked, from one file per area."""
    table = {}
    for p in sorted(ROOT.glob("schema/operations/*.json")):
        for name, meaning in json.loads(p.read_text()).items():
            if name in table:
                sys.exit(f"{p.name}: the operation {name} exists already")
            table[name] = meaning
    return table


# ---------------------------------------------------------------- running

STARTED = []  # our process groups


def end_all(*_):
    """Stopped from outside: take along what we started, which would hold a license and a processor otherwise."""
    for child in STARTED:
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGKILL)
    sys.exit("stopped")


NOT_STARTED = 75  # an adapter's exit code: the system never started, for example because every license was in use


def not_started():
    sys.exit("The system didn't start, so this problem has no result and stays \"not run yet\". Everything before it is stored; run the same command again later.")


def run_job(system, python, args, home, job):
    path = [ROOT / "checker", ROOT / "systems/shared", *([Path(args.library).resolve()] if args.library else [])]
    env = {"PATH": "/usr/bin:/bin", "HOME": home, "RAYON_NUM_THREADS": "1", "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "PYTHONPATH": ":".join(map(str, path)),
           **({"SURVEY_PROGRAM": args.program} if args.program else {}),
           **{k: os.environ[k] for k in json.loads((ROOT / "systems" / system / "system.json").read_text()).get("environment", []) if k in os.environ}}
    # start_new_session: only this process group, which we started, is ever stopped
    # files for the output, because a pipe takes only 64 KB until someone reads it, and a longer answer would wait forever
    output, errors = tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace"), tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace")
    child = subprocess.Popen(["nice", "-n", "10", python, str(ROOT / "systems" / system / "adapter.py")], stdin=subprocess.PIPE, stdout=output,
                             stderr=errors, text=True, env=env, cwd=home, start_new_session=True)
    STARTED[:] = [c for c in STARTED if c.poll() is None] + [child]
    try:
        child.stdin.write(json.dumps(job))
        child.stdin.close()
    except BrokenPipeError:
        pass
    started, stopped, peak = time.monotonic(), None, 0
    while child.poll() is None:
        before = time.monotonic()
        time.sleep(0.1)
        _, memory, paused = group_usage(child.pid)
        peak = max(peak, memory)
        waiting = os.pread(errors.fileno(), 20, max(0, os.fstat(errors.fileno()).st_size - 10)).endswith(b"@@waiting\n")
        if paused or waiting:  # paused from outside, or without a license so far: that time doesn't count
            started += time.monotonic() - before
        if peak > MEMORY_KB or time.monotonic() - started > WALL_SECONDS:
            stopped = "too much memory" if peak > MEMORY_KB else "too slow (wall time)"
            os.killpg(child.pid, signal.SIGKILL)
            break
    code = child.wait()
    if code == NOT_STARTED:
        not_started()
    output.seek(0), errors.seek(0)
    out, err = output.read(), errors.read()
    output.close(), errors.close()
    lines = [x for x in out.splitlines() if x.startswith("{")]
    last = json.loads(lines[-1]) if lines else {"steps": []}
    if "at_step" in last or not lines:
        slow = bool(stopped) or code in (-signal.SIGXCPU, -signal.SIGKILL)
        error = err.strip().splitlines()[-1][:200] if err.strip() else ""
        last["stopped"] = (stopped or f"{job['cpu_seconds']} s of processor time") if slow else f"crash, exit {code}: {error}"
        last["slow"] = slow
    private = {"seconds": [s.pop("seconds", None) for s in last["steps"]], "peak_megabytes": peak // 1024, "wall_seconds": round(time.monotonic() - started, 1)}
    return last, private


class Series:
    """For a system whose start takes long: one process for up to `size` jobs, one after the other. The adapter clears everything
    between them. The limits hold for each job by itself, and a process that reaches one is ended."""

    def __init__(self, system, args, home, size):
        self.system, self.args, self.home, self.size, self.child, self.left = system, args, home, size, None, 0

    def start(self):
        self.end()
        env = {"PATH": "/usr/bin:/bin", "HOME": self.home, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "PYTHONPATH": f"{ROOT / 'checker'}:{ROOT / 'systems/shared'}", **({"SURVEY_PROGRAM": self.args.program} if self.args.program else {})}
        self.child = subprocess.Popen(["nice", "-n", "10", sys.executable, str(ROOT / "systems" / self.system / "adapter.py"), "series"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, start_new_session=True)
        STARTED[:] = [c for c in STARTED if c.poll() is None] + [self.child]
        self.left = self.size
        if "stopped" in self.read(3600, None)[0]:  # not ready: the adapter gives up by itself before that
            not_started()

    def end(self):
        if self.child and self.child.poll() is None:
            os.killpg(self.child.pid, signal.SIGKILL)  # only the group that we started
            self.child.wait()
        self.child = None

    def used(self):
        """(processor seconds, KB, whether it is paused from outside) of the group now"""
        return group_usage(self.child.pid)

    def read(self, wall, processor):
        """The next complete answer, or the reason why there is none."""
        last, started, before, peak = {"steps": []}, time.monotonic(), self.used()[0], 0
        text = b""
        while True:
            while select.select([self.child.stdout], [], [], 0)[0] and (new := os.read(self.child.stdout.fileno(), 1 << 20)):
                text += new
            while b"\n" in text:
                line, text = text.split(b"\n", 1)
                last = json.loads(line)
                if "at_step" not in last:
                    return last, peak
            if self.child.poll() is not None:
                return {**last, "stopped": f"crash, exit {self.child.returncode}", "slow": False}, peak
            tick = time.monotonic()
            time.sleep(0.05)
            seconds, memory, paused = self.used()
            if paused:  # that time doesn't count
                started += time.monotonic() - tick
            peak = max(peak, memory)
            why = f"{processor} s of processor time" if processor and seconds - before > processor else "too much memory" if memory > MEMORY_KB else "too slow (wall time)" if time.monotonic() - started > wall else None
            if why:
                self.end()
                return {**last, "stopped": why, "slow": True}, peak

    def run(self, job):
        if not self.child or self.child.poll() is not None or self.left <= 0:
            self.start()
        self.left -= 1
        started = time.monotonic()
        self.child.stdin.write(json.dumps(job).encode() + b"\n")
        self.child.stdin.flush()
        last, peak = self.read(WALL_SECONDS, job["cpu_seconds"])
        return last, {"seconds": [s.pop("seconds", None) for s in last["steps"]], "peak_megabytes": peak // 1024, "wall_seconds": round(time.monotonic() - started, 1)}


def shown(raw):
    """The last answer as one line of text."""
    from expressions import show
    if not raw["steps"] or "stopped" in raw:
        return ""
    a = raw["steps"][-1]
    if "shown" in a:
        return a["shown"]
    if a["kind"] == "none":
        return a["why"]
    if a["kind"] == "value":
        return show(a["value"])
    if a["kind"] == "truth":
        return str(a["value"]).lower()
    if a["kind"] == "values":
        return ", ".join(map(show, a["values"]))
    parts = []
    for c in a["cases"]:
        body = [", ".join(f"{k} = {show(v)}" for k, v in s.items()) for s in c.get("solutions", [])]
        body += [", ".join(f"{k} = {show(v)}" for k, v in f["element"].items()) + f" for {', '.join(f['parameters'])} in {', '.join(show(v) if isinstance(v, list) else str(v) for v in f['parameters'].values())}" for f in c.get("families", [])]
        body += [show(r) for r in c.get("implicit", [])] + ([show(c["region"])] if "region" in c else [])
        text = "; ".join(body) or ("no solution" if c.get("complete", True) else "not solved")
        parts.append(text if c.get("condition") in (None, ["const", "true"]) else f"[if {show(c['condition'])}] {text}")
    return " | ".join(parts)


def write(folder, head, rows, topics, only=None):
    """One result per line, so that changes are easy to read and to merge. `topics`: {id: topic}; `only`: the topics to write.
    A file that would stay the same isn't touched, so that several runs can work on different topics."""
    folder.mkdir(parents=True, exist_ok=True)
    texts = {"run.json": json.dumps({k: v for k, v in head.items() if k != "results"}, indent=1, ensure_ascii=False) + "\n"}
    files = {topic: [] for topic in only or [p.stem for p in folder.glob("*.json") if p.name != "run.json"]}
    for r in sorted((r for r in rows if not only or topics[r["id"]] in only), key=lambda r: (r["id"], r["way"])):
        files.setdefault(topics[r["id"]], []).append(json.dumps(r, ensure_ascii=False))
    texts.update({f"{topic}.json": "[\n " + ",\n ".join(lines) + "\n]\n" for topic, lines in files.items() if lines or (folder / f"{topic}.json").exists()})
    for name, text in texts.items():
        if not (folder / name).exists() or (folder / name).read_text() != text:
            part = folder / f".{name}.{os.getpid()}"  # complete or not at all, also if we are stopped now
            part.write_text(text)
            part.replace(folder / name)


def line(problem, way, row):
    return f"{row['summary']:18} {number(problem):9} {problem['name']} [{way['name']}] {row['answer'][:120]}  {'; '.join(row['notes'].values())[:160]}"


def run(args):
    from report import report
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, end_all)
    info = system_info(args.system)
    if SURVEY["status"] == "frozen" and edition_hash() != SURVEY["hash"]:
        sys.exit("The edition is frozen, but its files have changed. Results would not belong to it.")
    if info["install"] and not args.python:
        python = environment(args.system, ROOT / "systems" / args.system / info["install"])
    elif args.python or "program" in info:
        python = str(Path(args.python).absolute()) if args.python else sys.executable
    else:
        sys.exit(f"{info['name']} can't be installed by itself. {info['how']}")
    machine = f"{platform.system()} {platform.machine()}"
    folder_of_run = RESULTS / f"{args.system}-{info['version']}"
    adapter = files_hash([*(p for part in ("shared", args.system) for p in (ROOT / "systems" / part).rglob("*") if p.is_file() and "__pycache__" not in p.parts)])[:16]
    head = {"survey": SURVEY["name"], "edition": EDITION, "edition_hash": edition_hash(), "trial": SURVEY["trial"], "system": args.system, "name": info["name"], "version": info["version"], "build": info["build"],
            "machine": machine, "limits": {"processor_seconds": SURVEY["processor_seconds"], "megabytes": MEMORY_KB // 1000}}
    rows = {}
    if (folder_of_run / "run.json").exists():
        old = load(folder_of_run)
        if old["machine"] == machine:
            rows = {(r["id"], r["way"]): r for r in old["results"]}
        elif args.only:
            sys.exit("The machine changed since the stored run: run every problem, without --only.")
    wanted = [x.split(".")[-1] for x in args.only.split(",")] if args.only else None
    current = {(p["id"], w["name"]): (p, w, job_for(p, w)) for p in problems() for w in p["ways"]}
    rows = {k: r for k, r in rows.items() if k in current and r["job"] == job_hash(current[k][2])}
    topics = {p["id"]: p["topic"] for p, _, _ in current.values()}
    write(folder_of_run, head, rows.values(), topics)
    (ROOT / ".log").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as folder, open(ROOT / ".log" / f"{args.system}.jsonl", "a") as log:
        home = str(Path.home()) if "program" in info else folder  # a licensed program looks for its license at home
        series = Series(args.system, args, home, info["series"]) if info.get("series") else None
        if series:
            atexit.register(series.end)
        for key, (p, w, job) in sorted(current.items()):
            if p["id"] >= SURVEY["leaves_out"].get(args.system, {}).get("from", float("inf")):
                continue  # survey.json says why; they stay "not run yet"
            stands = key in rows and not args.again and not (args.changed and rows[key]["adapter"] != adapter)
            if stands or wanted and not {str(p["id"]), p["name"], p["topic"]} & set(wanted):
                continue
            raw, private = series.run(job) if series else run_job(args.system, python, args, home, job)
            log.write(json.dumps({"id": key[0], "way": key[1], **private}) + "\n")
            if "stopped" in raw or series and report(p, w, raw)["summary"] not in (*IN_PART, "not offered", "not supported yet"):  # once more, in a process of its own, before it is recorded
                if series:
                    series.end()
                raw, private = run_job(args.system, python, args, home, job)
                log.write(json.dumps({"id": key[0], "way": key[1], "repeated": True, **private}) + "\n")
            log.flush()
            if raw.pop("version", info["version"]) != info["version"]:
                sys.exit(f"This is another version than system.json says ({info['version']}).")
            v = report(p, w, raw)
            if v["summary"] not in ("right", "as asked", "not offered", "not supported yet"):
                raw, v = other_styles(args, home, python, info, p, w, job, raw, v, log, series)
            v = judged(args.system, p, w, raw)
            rows[key] = shortened({"id": key[0], "number": number(p), "way": key[1], **v, "answer": shown(raw), "date": datetime.date.today().isoformat(), "job": job_hash(job), "adapter": adapter, "raw": raw})
            print(line(p, w, rows[key]), flush=True)
            write(folder_of_run, head, [r for k, r in rows.items() if topics[k[0]] == p["topic"]], topics, [p["topic"]])


def confirmations(system):
    """{"ID WAY": {"call", "numbers"}}, or {"like": "ID WAY"} for an answer with the same cause as one that was repeated by hand."""
    return json.loads((RESULTS / "confirmed.json").read_text()).get(system, {})


def judging(*more):
    """The code that judges an answer."""
    from remembered import Deciding
    return Deciding(*more, extra="".join(map(inspect.getsource, (judged, judged_row, shortened, job_for, job_hash, shown, processor_seconds))) + json.dumps([SURVEY["processor_seconds"], SURVEY["converted_by_program_from"]]))


def judged(system, p, w, raw):
    """The report on an answer. "Wrong" stands only after someone has repeated it by hand."""
    from report import report
    found = report(p, w, raw)
    if found["summary"] == "wrong":
        if f"{p['id']} {w['name']}" not in confirmations(system):
            why = found["notes"].get("correct_why", "")
            found.update(summary="not confirmed yet", correct="undecided", notes={**found["notes"], "correct_why": f"not confirmed by hand yet: {why}"})
    return found


LONGEST = 100_000  # characters of a stored answer


def shortened(row):
    """The row as it is stored: of a very long answer only its beginning, its length, and its hash, with the verdict that it had as a whole."""
    text = json.dumps(row["raw"], ensure_ascii=False)
    if len(text) <= LONGEST:
        return row
    steps = [{"name": s["name"], "kind": "shortened", **({"call": s["call"][:1500]} if "call" in s else {})} for s in row["raw"]["steps"]]
    answer = {"beginning": row["answer"][:1000], "characters": len(text), "sha256": hashlib.sha256(text.encode()).hexdigest()}
    return {**row, "answer": row["answer"][:1000], "raw": {"steps": steps, "shortened": answer}}


def judged_row(system, p, w, r):
    """A stored answer under the present checker. A shortened one keeps its verdict, and only what was repeated by hand since then changes it."""
    if "shortened" not in r["raw"]:
        return shortened({**r, **judged(system, p, w, r["raw"]), "answer": shown(r["raw"]), "number": number(p)})
    r = {**r, "number": number(p)}
    if r["summary"] == "not confirmed yet" and f"{p['id']} {w['name']}" in confirmations(system):
        r.update(summary="wrong", correct="no", notes={**r["notes"], "correct_why": r["notes"]["correct_why"].removeprefix("not confirmed by hand yet: ")})
    return r


def other_styles(args, home, python, info, p, w, job, raw, v, log, series=None):
    """Before an answer counts as wrong or incomplete, the system is asked again in the other documented styles that its adapter knows.
    The first right answer stands, otherwise the one in the usual style; the rest are listed in raw["also_asked"]."""
    from report import report
    tried, best = [], (raw, v)
    for style in info.get("styles", []):
        again = {**job, "style": style}  # in the same kernel: a second one would wait for a licence while ours holds one and does nothing
        other, private = series.run(again) if series else run_job(args.system, python, args, home, again)
        log.write(json.dumps({"id": p["id"], "way": w["name"], "style": style, **private}) + "\n")
        other.pop("version", None)
        if not other["steps"] and "stopped" not in other:
            continue
        found = report(p, w, other)
        tried.append((other, found))
        if found["summary"] == "right":
            best = other, found
            break
    rest = [x for x in [(raw, v), *tried] if x[0] is not best[0]]
    if rest:
        best[0]["also_asked"] = [{"call": "; ".join(s["call"] for s in r["steps"] if "call" in s), "summary": f["summary"], "answer": shown(r)[:400]} for r, f in rest]
    return best


def judge_some(task):
    """[(key before, row), ...]: some stored answers under the present checker."""
    import extend  # noqa: F401  (more kinds of checks)
    system, some = task
    return [(k, judged_row(system, p, w, r)) for k, p, w, r in some]


def judge_again(jobs, all_of_them, only):
    """The stored answers under the present checker. Answers themselves don't change. What was judged before by the same code is left out."""
    from remembered import Remembered, in_parallel, key, parts
    current, changed, code, judged_now = {(p["id"], w["name"]): (p, w) for p in problems() for w in p["ways"]}, 0, judging(), 0
    topics = {p["id"]: p["topic"] for p, _ in current.values()}
    for path in stored_runs():
        d, confirmed = load(path, only), confirmations(json.loads((path / "run.json").read_text())["system"])
        rows = {(r["id"], r["way"]): r for r in d["results"] if (r["id"], r["way"]) in current and job_hash(job_for(*current[r["id"], r["way"]])) == r["job"]}
        known, new = Remembered(CACHE / f"judge-{path.name}.json", all_of_them), []
        its_key = lambda p, w, r: key(code.about(p, r), d["system"], p, w["name"], r, confirmed.get(f"{r['id']} {r['way']}"))
        for at, r in rows.items():
            if known.get(k := its_key(*current[at], r)) is None:
                new.append((k, *current[at], r))
        for found in in_parallel(judge_some, [(d["system"], some) for some in parts(new, 10)], jobs, path.name):
            for _, r in found:
                at = r["id"], r["way"]
                known.add(its_key(*current[at], r), 1)
                if r["summary"] != rows[at]["summary"]:
                    changed += 1
                    print(f"{d['name']}: {rows[at]['summary']} -> {line(*current[at], r)}")
                rows[at] = r
        judged_now += len(new)
        d["edition_hash"] = edition_hash()
        write(path, d, rows.values(), topics, only)
        known.save(not only)
    print(f"{judged_now} answers judged, {changed} summaries changed")


def doubts(args):
    """The answers that failed their check and that nobody has looked at, in groups that probably have one cause, the largest first."""
    sys.path.insert(0, str(ROOT / "tests"))
    from causes import cause
    current, groups = {(p["id"], w["name"]): (p, w) for p in problems() for w in p["ways"]}, {}
    for path in stored_runs():
        d = load(path, args.only)
        for r in d["results"]:
            if r["summary"] == "not confirmed yet" and (not args.system or d["system"] == args.system):
                groups.setdefault((d["system"], *cause(*current[r["id"], r["way"]], r)), []).append(r)
    for (system, *why), rows in sorted(groups.items(), key=lambda x: (-len(x[1]), x[0])):
        print(f"{len(rows)} times {system}: {'; '.join(why)}")
        for r in rows if args.long else rows[:3]:
            print(f"    {r['id']} {r['way']}: {current[r['id'], r['way']][0]['text'][:110]}\n        gave {r['answer'][:110]}\n        {r['notes'].get('correct_why', '').removeprefix('not confirmed by hand yet: ')[:160]}")
        if len(rows) > 3 and not args.long:
            print("    and " + ", ".join(f"{r['id']} {r['way']}" for r in rows[3:]))
    print(f"{sum(map(len, groups.values()))} answers in {len(groups)} groups")


def settle(args):
    """Takes what independent systems agree on as the right answer of the problems that have none, and lists those where answers differ."""
    sys.path[:0] = [str(ROOT / "checker"), str(ROOT / "systems/shared")]
    from agreement import SHORTEST, settled
    from expressions import parse
    from report import size
    answers = {}
    for path in stored_runs():
        d = load(path, args.only)
        for r in d["results"]:
            if r["way"] == "direct":
                answers.setdefault(r["id"], []).append((d["system"], f"{d['name']} {d['version']}", r))
    # also those whose value our checker can't calculate for any answer
    undecided = lambda rows: rows and all(r["summary"] == "not supported yet" and r["correct"] == "undecided" for _, _, r in rows if r["outcome"] == "answered") and any(r["outcome"] == "answered" for _, _, r in rows)
    waiting = [p for p in problems() if (not args.only or p["topic"] in args.only) and (p["check"]["method"] == "agreement" or p["check"] == {"method": "computed"} and undecided(answers.get(p["id"])) or p["reference"]["how"].startswith(SHORTEST))]
    counts = Counter()
    for p in waiting:
        state, text, how = settled(p, answers.get(p["id"], []))
        simplify = p["problem"]["operation"] == "simplify"
        if simplify and "value" in p["check"] and (state != "settled" or size(parse(text, p["functions"])) >= size(parse(p["check"]["value"], p["functions"]))):
            continue  # nobody has found a shorter form since
        counts[state] += 1
        if state == "settled":
            file = ROOT / "problems" / p["topic"] / f"{p['id']}.json"
            file.write_text(json.dumps({**p, "check": {"method": "equals", "value": text, **({"short_form": True} if simplify else {})}, "reference": {"kind": "direct" if simplify else "agreement", "how": how}}, indent=1, ensure_ascii=False) + "\n")
        elif state == "differ" or args.long:
            print(f"{p['id']} {state}: {p['text'][:150]}\n    {how}")
    print(", ".join(f"{n} {k}" for k, n in counts.items()) or "no problem waits for an answer", "; now run judge" if counts["settled"] else "", sep="")


def confirm(args):
    """Notes in confirmed.json that answers have the same cause as one that was repeated by hand."""
    path, stored = RESULTS / "confirmed.json", {f"{r['id']} {r['way']}": r for p in stored_runs() for d in [load(p)] if d["system"] == args.system for r in d["results"]}
    everything = json.loads(path.read_text())
    ours, same = everything.setdefault(args.system, {}), [x if " " in x else f"{x} direct" for x in args.same]
    if "call" not in ours.get(args.like, {}):
        sys.exit(f"{args.like} isn't in {path.name} with its call and numbers. Repeat it by hand first.")
    if unknown := [x for x in same if stored.get(x, {}).get("summary") != "not confirmed yet"]:
        sys.exit(f"not waiting for a look: {', '.join(unknown)}")
    ours.update({x: {"like": args.like} for x in same})
    path.write_text(json.dumps(everything, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(same)} answers noted; now run judge")


def main():
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = args.add_subparsers(dest="command", required=True)
    r = commands.add_parser("run", help="run one system")
    r.add_argument("system", choices=sorted(p.parent.name for p in ROOT.glob("systems/*/system.json")))
    r.add_argument("--only", help="problems (number, last part of it, or name) or topics, with commas between them")
    r.add_argument("--python", help="an interpreter that already has the system")
    r.add_argument("--program", help="a program to use instead of the one that is found")
    r.add_argument("--again", action="store_true", help="also repeat what is stored; otherwise only new and changed problems run")
    r.add_argument("--changed", action="store_true", help="also repeat what an older version of the adapter answered")
    r.add_argument("--library", help="a folder to add to its module path")
    d = commands.add_parser("draft", help="try records that have no id yet, with the answers beside them")
    d.add_argument("paths", nargs="+")
    d.add_argument("--kinds", action="append", default=[], help="a folder with further kinds of checks")
    q = commands.add_parser("doubts", help="the answers that failed their check and that nobody has repeated by hand, in groups by likely cause")
    q.add_argument("system", nargs="?")
    q.add_argument("--long", action="store_true", help="show every answer of each group")
    w = commands.add_parser("settle", help="take what independent systems agree on as the right answer where none is known, and list where they differ")
    w.add_argument("--only", type=lambda x: x.split(","), help="topics, with commas between them")
    w.add_argument("--long", action="store_true", help="also list the problems that only one system answers")
    f = commands.add_parser("confirm", help="note that answers have the same cause as one that was repeated by hand")
    f.add_argument("system")
    f.add_argument("like", help='the one that was repeated, such as "2178 direct"')
    f.add_argument("same", nargs="+", help='the others, such as 2177 or "2180 better"')
    for name in ("judge", "check"):
        c = commands.add_parser(name, help="only what changed since it last passed")
        c.add_argument("--all", action="store_true", help="everything, whatever passed before")
        c.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2), help="processes at once (default: half of the cores)")
        q = [q, c] if not isinstance(q, list) else [*q, c]
    for c in q:
        c.add_argument("--only", type=lambda x: x.split(","), help="topics, with commas between them")
    for name in ("page", "hash"):
        commands.add_parser(name)
    parsed = args.parse_args()
    if parsed.command == "hash":
        return print(edition_hash())
    if sys.version_info < (3, 11):
        sys.exit("Python 3.11 or later, please.")
    if parsed.command == "page":
        sys.path.insert(0, str(ROOT / "site"))
        sys.dont_write_bytecode = True
        from build import build
        return build()
    own = environment("checker", ROOT / "checker/requirements.txt")
    if Path(sys.prefix).resolve() != (ENVIRONMENTS / "checker").resolve():
        os.execv(own, [own, str(ROOT / "survey.py"), *sys.argv[1:]])
    sys.path[:0] = [str(ROOT / "checker"), str(ROOT / "tests"), str(ROOT / "site")]
    sys.dont_write_bytecode = True
    if parsed.command == "run":
        run(parsed)
    elif parsed.command == "judge":
        judge_again(parsed.jobs, parsed.all, parsed.only)
    elif parsed.command == "doubts":
        doubts(parsed)
    elif parsed.command == "confirm":
        confirm(parsed)
    elif parsed.command == "settle":
        settle(parsed)
    elif parsed.command == "draft":
        from drafts import main as drafts
        drafts(ROOT, parsed.paths, parsed.kinds)
    else:
        from records_and_checker import main as check
        check(parsed.jobs, parsed.all, parsed.only)


if __name__ == "__main__":
    main()

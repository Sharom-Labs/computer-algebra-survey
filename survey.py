#!/usr/bin/env python3
"""The one command of the survey (Python 3.11 or later, macOS or Linux).

    python3 survey.py run bela             run one system on every problem, judge the answers, store the results
    python3 survey.py run bela --only P0007
    python3 survey.py run verin --python PATH   use an interpreter that already has the system
    python3 survey.py judge                judge the stored answers again
    python3 survey.py page                 write site/index.html from the stored results
    python3 survey.py check                check the records, the checker, and the results
    python3 survey.py hash                 the hash over problems, schema, checker, and rules
"""
import argparse
import datetime
import hashlib
import json
import os
import platform
import signal
import subprocess
import sys
import tempfile
import time
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENVIRONMENTS = ROOT / ".environments"
CPU_SECONDS, WALL_SECONDS, MEMORY_KB = 60, 1500, 3_500_000
SURVEY = json.loads((ROOT / "survey.json").read_text())
EDITION = SURVEY["edition"] + ("-draft" if SURVEY["status"] == "draft" else "")
RESULTS = ROOT / "results" / EDITION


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


def edition_hash():
    return files_hash([ROOT / "RULES.md", *ROOT.glob("problems/**/*.json"), *ROOT.glob("schema/*.json"), *ROOT.glob("checker/*.py"), ROOT / "checker/requirements.txt"])


def problems_hash():
    """Stored answers belong to these problems; the checker and the rules can change without a new run."""
    return files_hash(ROOT.glob("problems/**/*.json"))


def system_info(system):
    return json.loads((ROOT / "systems" / system / "system.json").read_text())


def problems():
    return sorted((json.loads(p.read_text()) for p in ROOT.glob("problems/*/*.json")), key=lambda p: p["id"])


def result_files():
    return sorted(RESULTS.glob("*.json"))


# ---------------------------------------------------------------- running

def run_way(system, python, library, home, problem, way):
    job = json.dumps({"problem": problem, "way": way, "cpu_seconds": CPU_SECONDS})
    path = [ROOT / "checker", ROOT / "systems/shared", *([Path(library).resolve()] if library else [])]
    env = {"PATH": "/usr/bin:/bin", "HOME": home, "RAYON_NUM_THREADS": "1", "PYTHONHASHSEED": "0", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "PYTHONPATH": ":".join(map(str, path))}
    # start_new_session: only this process group, which we started, is ever stopped
    child = subprocess.Popen(["nice", "-n", "10", python, str(ROOT / "systems" / system / "adapter.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, env=env, cwd=home, start_new_session=True)
    try:
        child.stdin.write(job)
        child.stdin.close()
    except BrokenPipeError:
        pass
    started, stopped, peak = time.monotonic(), None, 0
    while child.poll() is None:
        time.sleep(0.05)
        rss = subprocess.run(["ps", "-o", "rss=", "-p", str(child.pid)], capture_output=True, text=True).stdout.strip()
        peak = max(peak, int(rss or 0))
        if peak > MEMORY_KB or time.monotonic() - started > WALL_SECONDS:
            stopped = "too much memory" if peak > MEMORY_KB else "too slow (wall time)"
            os.killpg(child.pid, signal.SIGKILL)
            break
    out, err = child.stdout.read(), child.stderr.read()
    code = child.wait()
    lines = [x for x in out.splitlines() if x.startswith("{")]
    last = json.loads(lines[-1]) if lines else {"steps": []}
    if "at_step" in last or not lines:
        slow = bool(stopped) or code in (-signal.SIGXCPU, -signal.SIGKILL)
        error = err.strip().splitlines()[-1][:200] if err.strip() else ""
        last["stopped"] = (stopped or f"{CPU_SECONDS} s of processor time") if slow else f"crash, exit {code}: {error}"
        last["slow"] = slow
    last["peak_megabytes"] = peak // 1024
    return last


def verdict(problem, way, raw):
    from check import judge, result
    if "stopped" in raw:
        return result("too slow" if raw["slow"] else "no answer", f"{raw['stopped']} in step {raw.get('at_step', 'start')}")
    return judge(problem, way, raw["steps"][-1])


def shown(raw):
    """The last answer as one line of text."""
    from expressions import show
    if not raw["steps"] or "stopped" in raw:
        return ""
    a = raw["steps"][-1]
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
        text = "; ".join(body) or "no solution"
        parts.append(text if c.get("condition") in (None, ["const", "true"]) else f"[if {show(c['condition'])}] {text}")
    return " | ".join(parts)


def write(path, document):
    """One result per line, so that changes are easy to read."""
    head = {k: v for k, v in document.items() if k != "results"}
    text = json.dumps(head, indent=1, ensure_ascii=False)[:-2] + ',\n "results": [\n  ' + ",\n  ".join(json.dumps(r, ensure_ascii=False) for r in document["results"]) + "\n ]\n}\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def run(args):
    info = system_info(args.system)
    if SURVEY["status"] == "frozen" and edition_hash() != SURVEY["hash"]:
        sys.exit("The edition is frozen, but its files have changed. Results would not belong to it.")
    if not args.python and not info["install"]:
        sys.exit(f"{info['name']} can't be installed by itself. {info['how']}")
    python = str(Path(args.python).absolute()) if args.python else environment(args.system, ROOT / "systems" / args.system / info["install"])
    machine = f"{platform.system()} {platform.machine()}"
    path = RESULTS / f"{args.system}-{info['version']}.json"
    adapter = files_hash([*ROOT.glob("systems/shared/*.py"), *(p for p in (ROOT / "systems" / args.system).glob("*") if p.is_file())])
    head = {"survey": SURVEY["name"], "edition": EDITION, "edition_hash": edition_hash(), "problems_hash": problems_hash(), "trial": SURVEY["trial"], "system": args.system, "name": info["name"], "version": info["version"], "build": info["build"],
            "adapter_hash": adapter, "machine": machine, "date": datetime.date.today().isoformat(), "limits": {"processor_seconds": CPU_SECONDS, "megabytes": MEMORY_KB // 1000}}
    rows = {}
    if args.only and path.exists():
        old = json.loads(path.read_text())
        if any(old[k] != head[k] for k in ("problems_hash", "adapter_hash", "machine")):
            sys.exit("The problems, adapter, or machine changed since the stored run: run every problem again, without --only.")
        rows = {(r["id"], r["way"]): r for r in old["results"]}
    with tempfile.TemporaryDirectory() as home:
        for p in problems():
            if args.only and args.only not in (p["id"], p["name"], p["topic"]):
                continue
            for w in p["ways"]:
                raw = run_way(args.system, python, args.library, home, p, w)
                if raw.pop("version", info["version"]) != info["version"]:
                    sys.exit(f"This interpreter has another version than system.json says ({info['version']}).")
                v = verdict(p, w, raw)
                rows[p["id"], w["name"]] = {"id": p["id"], "way": w["name"], "verdict": v["verdict"], "why": v["why"], "answer": shown(raw), "raw": raw}
                print(f"{v['verdict']:10} {p['id']} {p['name']} [{w['name']}] {rows[p['id'], w['name']]['answer'][:120]}  {v['why'][:120]}", flush=True)
                write(path, {**head, "results": [rows[k] for k in sorted(rows)]})


def judge_again():
    """The stored answers under the present checker. Answers themselves don't change."""
    by_id, changed = {p["id"]: p for p in problems()}, 0
    for path in result_files():
        d = json.loads(path.read_text())
        if d["problems_hash"] != problems_hash():
            sys.exit(f"{path.name}: the problems changed since this run. Run the system again.")
        for r in d["results"]:
            p = by_id[r["id"]]
            v = verdict(p, next(w for w in p["ways"] if w["name"] == r["way"]), r["raw"])
            if v["verdict"] != r["verdict"]:
                changed += 1
                print(f"{d['name']} {r['id']} [{r['way']}]: {r['verdict']} -> {v['verdict']}")
            r.update(verdict=v["verdict"], why=v["why"], answer=shown(r["raw"]))
        d["edition_hash"] = edition_hash()
        write(path, d)
    print(f"{changed} verdicts changed")


def main():
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = args.add_subparsers(dest="command", required=True)
    r = commands.add_parser("run", help="run one system")
    r.add_argument("system", choices=sorted(p.parent.name for p in ROOT.glob("systems/*/system.json")))
    r.add_argument("--only", help="one problem (id or name) or one topic")
    r.add_argument("--python", help="an interpreter that already has the system")
    r.add_argument("--library", help="a folder to add to its module path")
    for name in ("judge", "page", "check", "hash"):
        commands.add_parser(name)
    parsed = args.parse_args()
    if parsed.command == "hash":
        return print(edition_hash())
    if sys.version_info < (3, 11):
        sys.exit("Python 3.11 or later, please.")
    own = environment("checker", ROOT / "checker/requirements.txt")
    if Path(sys.prefix) != ENVIRONMENTS / "checker":
        os.execv(own, [own, str(ROOT / "survey.py"), *sys.argv[1:]])
    sys.path[:0] = [str(ROOT / "checker"), str(ROOT / "tests"), str(ROOT / "site")]
    sys.dont_write_bytecode = True
    if parsed.command == "run":
        run(parsed)
    elif parsed.command == "judge":
        judge_again()
    elif parsed.command == "page":
        from build import build
        build()
    else:
        from records_and_checker import main as check
        check()


if __name__ == "__main__":
    main()

"""Shared by all adapters written in Python: reads one job on stdin, runs its steps, writes the answers.

The process limits its own processor time; survey.py watches wall time and memory.
Only problems in the survey's own form run here, never the text of an author's program.

Two further kinds of job: `before` holds jobs to run first in the same process (is the answer the same afterwards?), and
`then` holds a job to run after this one was interrupted with Ctrl-C (does the session still work?).
"""
import json
import os
import resource
import subprocess
import sys
import time
import traceback
import warnings
from pathlib import Path


def run(system, job, out, progress):
    """Runs the steps of one job; `out` always holds what is known so far."""
    problem, way = job["problem"], job["way"]
    engine = system({**problem["symbols"], **way.get("symbols", {})}, problem.get("functions", []), problem.get("assume", []), {**problem.get("options", {}), **way.get("options", {})})
    results = {}
    for step in way["steps"]:
        out["at_step"] = step["name"]
        progress(out)
        start = time.process_time()
        with warnings.catch_warnings(record=True) as warned:
            warnings.simplefilter("always")
            try:
                raw, answer = engine.run(step, results)
                results[step["name"]] = raw
            except NotImplementedError as error:
                # raised by an adapter: there is no command for it; raised inside the system: the command exists, but gives up
                ours = Path(__file__).resolve().parent.parent in Path(traceback.extract_tb(error.__traceback__)[-1].filename).resolve().parents
                answer = {"kind": "none", "why": (f"not offered: {error}" if ours else f"can't decide: NotImplementedError: {error}")[:300]}
            except (KeyboardInterrupt, SystemExit):
                raise
            except BaseException as error:  # a Rust panic is a BaseException
                answer = {"kind": "none", "why": f"{type(error).__name__}: {error}"[:300]}
        said = sorted({f"warning: {str(w.message).strip().splitlines()[0][:100]}" for w in warned if str(w.message).strip() and not issubclass(w.category, (DeprecationWarning, PendingDeprecationWarning))})
        if said:
            answer["claims"] = [*answer.get("claims", []), *said]
        answer["seconds"] = round(time.process_time() - start, 4)
        out["steps"].append({"name": step["name"], **answer})
        if answer["kind"] == "none":
            break
    del out["at_step"]


def megabytes():
    """Memory in use now, not the peak."""
    return int(subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())], capture_output=True, text=True).stdout or 0) // 1024


def main(system):
    job = json.load(sys.stdin)
    resource.setrlimit(resource.RLIMIT_CPU, (job["cpu_seconds"], job["cpu_seconds"] + 2))
    # The driver keeps the last complete line, so a killed run still says which step it was in.
    out = {"version": system.version, "steps": []}
    progress = lambda o: print(json.dumps(o), flush=True)
    silent = lambda o: None
    for other in job.get("before", []):
        run(system, other, {"steps": []}, silent)
    if "then" in job:
        before = megabytes()
        try:
            run(system, job, out, progress)
            out["interrupted"] = False
        except KeyboardInterrupt:
            out.update(interrupted=True, processor_seconds_at_reaction=round(time.process_time(), 2), megabytes_before=before, megabytes_at_reaction=megabytes())
            progress(out)
            after = {"steps": []}
            run(system, job["then"], after, silent)
            out.update(then=after, megabytes_after=megabytes())
    else:
        run(system, job, out, progress)
    out.pop("at_step", None)
    progress(out)
    sys.stdout.flush()
    os._exit(0)

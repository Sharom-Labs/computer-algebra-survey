"""Shared by all adapters written in Python: reads one job on stdin, runs its steps, writes the answers.

The process limits its own processor time; survey.py watches wall time and memory.
Only problems in the survey's own form run here, never the text of an author's program.
"""
import json
import os
import resource
import sys
import time


def main(system):
    job = json.load(sys.stdin)
    resource.setrlimit(resource.RLIMIT_CPU, (job["cpu_seconds"], job["cpu_seconds"] + 2))
    problem, way = job["problem"], job["way"]
    declared = {**problem["symbols"], **way.get("symbols", {})}
    options = {**problem.get("options", {}), **way.get("options", {})}
    engine = system(declared, problem.get("functions", []), problem.get("assume", []), options)
    results, out = {}, {"steps": []}
    # The driver keeps the last complete line, so a killed run still says which step it was in.
    out["version"] = engine.version
    for step in way["steps"]:
        out["at_step"] = step["name"]
        print(json.dumps(out), flush=True)
        start = time.process_time()
        try:
            raw, answer = engine.run(step, results)
            results[step["name"]] = raw
        except NotImplementedError as error:
            answer = {"kind": "none", "why": f"not offered: {error}"[:300]}
        except RecursionError:
            answer = {"kind": "none", "why": "RecursionError"}
        except BaseException as error:  # a Rust panic is a BaseException
            if isinstance(error, (KeyboardInterrupt, SystemExit)):
                raise
            answer = {"kind": "none", "why": f"{type(error).__name__}: {error}"[:300]}
        answer["seconds"] = round(time.process_time() - start, 4)
        out["steps"].append({"name": step["name"], **answer})
        if answer["kind"] == "none":
            break
    del out["at_step"]
    print(json.dumps(out), flush=True)
    sys.stdout.flush()
    os._exit(0)

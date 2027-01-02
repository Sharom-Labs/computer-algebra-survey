"""A session of its own beside the adapter, for systems written in Python. The adapter starts it and watches it from outside:

    python3 session.py ADAPTER    one job as a line of JSON on standard input, lines of JSON as answers

    {"interrupt": step, "size": n, "letters": ...}   runs the long calculation until Ctrl-C, several times, then answers step["then"]
    {"grow": step, "size": n, ...}                   one size
    {"alone": step, ...}                             one step, with as many threads as the system likes
    {"open": file, "then": [step, ...], ...}         opens a saved file and goes on with it
"""
import base64
import json
import os
import pickle
import resource
import runpy
import signal
import subprocess
import sys
import time
import warnings

import processes
from area_files import NotOffered, why_none

AFTER, AT_ONCE, SECONDS = 3, 1, 30  # processor time: before the interrupt, and the two limits of its classes
ENOUGH = 25  # after this much processor time there is no further round, because a process has 60 s
MEGABYTES = 3300  # a little below the limit of survey.py, which would end the adapter too
BUSY = False


def letters(system):
    """The letters of a problem for another process. Our own data, so pickle is safe here."""
    known = {k: getattr(system, k) for k in ("symbols", "back", "facts") if hasattr(system, k)}
    return {"letters": base64.b64encode(pickle.dumps(known)).decode(), "functions": list(system.functions)}


def engine_of(adapter, job):
    """The adapter's class, without running a job."""
    here = runpy.run_path(adapter, run_name="adapter")
    classes = [c for c in here.values() if isinstance(c, type) and hasattr(c, "run") and hasattr(c, "version")]
    engine = max(classes, key=lambda c: len(c.__mro__))({}, job.get("functions", []), [], job.get("options", {}))
    if "letters" in job:
        vars(engine).update(pickle.loads(base64.b64decode(job["letters"])))
    return engine


def one(engine, step, results=None):
    try:
        return engine.run(step, results or {})[1]
    except Exception as error:
        return {"kind": "none", "why": why_none(error)}


ENGINE = None


def in_process(arguments):
    """One question in a worker process."""
    global ENGINE
    adapter, job, step = arguments
    ENGINE = ENGINE or engine_of(adapter, job)
    return one(ENGINE, step)


# ---------------------------------------------------------------- inside the session

def say(o):
    print(json.dumps(o), flush=True)


def on_interrupt(number, frame):
    """As at Python's own prompt: pressing the key again after the calculation has stopped changes nothing."""
    if BUSY:
        raise KeyboardInterrupt


def interrupted(engine, problem, size):
    from sized_steps import sized
    global BUSY
    step, results = sized(problem, size), {}
    for s in problem["before"]:
        results[s["name"]] = engine.run(s, results)[0]
    memory = [processes.megabytes()]
    for k in range(3):
        if k and time.process_time() > ENOUGH:
            break
        try:
            try:
                BUSY = True
                say({"running": True})
                raw = engine.run(step, results)
                del raw
                BUSY = False
                return say({"finished": True})
            finally:
                BUSY = False
        except KeyboardInterrupt:  # an engine may raise one of its own, and then Python's comes too
            say({"reacted": time.process_time()})
            sys.stdin.readline()  # the other side has sent everything it wants to send
        except Exception as error:
            return say({"none": why_none(error)})
        memory.append(processes.megabytes())
    say({"then": [one(engine, s, results) for s in problem["then"]], "memory": memory})


def main():
    signal.signal(signal.SIGINT, on_interrupt)
    warnings.simplefilter("ignore")
    job = json.loads(sys.stdin.readline())
    del sys.argv[0]  # so that a session started from here finds the adapter too
    engine = engine_of(sys.argv[0], job)
    if "interrupt" in job:
        interrupted(engine, job["interrupt"], job["size"])
    elif "alone" in job:
        say({"answer": one(engine, job["alone"])})
    elif "grow" in job:
        try:
            say({"answer": engine.run({**job["grow"], "size": job["size"]}, {})[1]})
        except MemoryError:
            say({"ended": "memory", "why": "MemoryError"})
        except (NotImplementedError, NotOffered) as error:
            say({"none": why_none(error)})
        except Exception as error:
            say({"ended": "clean error", "why": f"{type(error).__name__}: {error}"[:150]})
    else:
        say({"opened": engine.run({"operation": "open_saved", **job}, {})[1]})
    sys.stdout.flush()
    os._exit(0)


# ---------------------------------------------------------------- outside

def start(job, limit=None):
    """In the adapter's own group, so that survey.py's limits hold for both."""
    free = {k: v for k, v in os.environ.items() if k != "RAYON_NUM_THREADS" or "alone" not in job}  # survey.py allows one thread
    child = subprocess.Popen([sys.executable, "-B", __file__, os.path.abspath(sys.argv[0])], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace", env=free,
                             preexec_fn=(lambda: resource.setrlimit(resource.RLIMIT_CPU, (limit, limit + 1))) if limit else None)
    child.stdin.write(json.dumps(job) + "\n")
    child.stdin.flush()
    return child


def reader(child):
    """A queue of its answers; None at the end."""
    import queue
    import threading
    lines = queue.Queue()

    def read():
        for line in child.stdout:
            if line.startswith("{"):
                lines.put(json.loads(line))
        lines.put(None)
    threading.Thread(target=read, daemon=True).start()
    return lines


def used(child):
    """Its processor time in seconds; None when it is gone."""
    now = processes.one(child.pid) if child.poll() is None else None
    return now and now[0]


def level(memory):
    """Three interrupts of the same calculation: does each need more?"""
    if len(memory) < 4:
        return "not measured"
    before, first, last = memory[0], memory[1], memory[-1]
    return "grows" if last - first > max(50, 0.25 * (first - before)) else "given back" if last - before < 50 else "used again"


def stop(child):
    if child.poll() is None:
        child.kill()
    child.wait()
    for pipe in (child.stdin, child.stdout):
        try:
            pipe.close()
        except OSError:  # it is gone already, with something unread
            pass


def ctrl_c(job, presses):
    """One size; None if it was finished before the interrupt."""
    child = start(job)
    lines, worst = reader(child), 0.0
    out = {"kind": "interrupt", "how": "Ctrl-C", "reaction": "never", "session": "ended", "then": [], "memory": "not measured"}
    how_late = lambda: "at once" if worst < AT_ONCE else "seconds"
    try:
        while True:
            line = lines.get()
            if line is None:
                return {**out, "reaction": how_late()}
            if "then" in line:
                return {**out, "reaction": how_late(), "session": "alive", "then": line["then"], "memory": level(line["memory"])}
            if "finished" in line:
                return None
            if "none" in line:
                return {"kind": "none", "why": line["none"]}
            if "running" not in line:
                continue
            begin = used(child) or 0
            while lines.empty() and (now := used(child)) is not None and now - begin < AFTER:
                time.sleep(0.1)
            if not lines.empty():
                continue
            sent = used(child) or 0
            for _ in range(presses):
                child.send_signal(signal.SIGINT)
                time.sleep(0.05)
            while lines.empty() and (now := used(child)) is not None and now - sent < SECONDS:
                time.sleep(0.1)
            if lines.empty() and child.poll() is None:
                return {**out, "session": "alive"}
            reply = lines.get()
            if reply is None:
                return {**out, "reaction": how_late()}
            if "finished" in reply:
                return None
            if "none" in reply:
                return {"kind": "none", "why": reply["none"]}
            worst = max(worst, reply["reacted"] - sent)
            child.stdin.write("\n")
            child.stdin.flush()
    finally:
        stop(child)


def alone(system, step):
    """One step in a process that may use as many threads as the system likes."""
    child = start({"alone": step, **letters(system)})
    line = reader(child).get()
    stop(child)
    return line["answer"] if line else {"kind": "none", "why": f"the process ended with exit {child.returncode}"}


def interrupt(system, step):
    for size in step["sizes"]:
        got = ctrl_c({"interrupt": step, "size": size, **letters(system)}, step["interrupts"])
        if got:
            return {**got, "size": size} if got["kind"] == "interrupt" else got
    return {"kind": "interrupt", "how": "none", "reaction": "finished", "session": "alive", "then": [], "memory": "not measured"}


def grow(system, step, seconds):
    """Each size in a process of its own, until one doesn't work or the `seconds` of processor time for all of them are used up."""
    out, left = [], seconds
    for n in step["sizes"]:
        if left < 1:
            out.append({"size": n, "ended": "time", "why": "no processor time left"})
            break
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        child = start({"grow": step, "size": n, **letters(system)}, int(left))
        lines, line, ended = reader(child), None, None
        while lines.empty():
            if processes.group_usage(os.getpgrp())[1] > 1024 * MEGABYTES:
                ended = "memory"
                stop(child)
                break
            time.sleep(0.05)
        line = None if ended else lines.get()
        stop(child)
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        left -= after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime
        if line and "none" in line:
            return {"kind": "none", "why": line["none"]}
        if not line and not ended and child.returncode > 0:  # Python ended by an error outside the calculation: ours
            return {"kind": "none", "why": f"not supported yet: our own session ended with exit {child.returncode}"}
        if line and "answer" in line:
            out.append({"size": n, "answer": line["answer"]})
            continue
        if line:
            out.append({"size": n, **line})
        else:
            ended = ended or ("time" if child.returncode == -signal.SIGXCPU else "crash")
            out.append({"size": n, "ended": ended, "why": {"memory": f"more than {MEGABYTES:,} MB", "time": f"{seconds} s of processor time for all sizes"}.get(ended, f"exit {child.returncode}")})
        break
    return {"kind": "sizes", "results": out}


if __name__ == "__main__":
    main()

"""Checks for work with several cores, very large expressions, and saved files. What an answer looks like is said at each function.

They judge the answers only. Time, and how many cores were busy, are facts beside them.
"""
import sys

import mpmath as mp

from check import _findings, found
from evaluate import Unknown
from expressions import show

sys.set_int_max_str_digits(0)


def put(e, name, new):
    """The tree with one letter replaced."""
    if e == name:
        return new
    if isinstance(e, list):
        return e if e[:1] in (["const"], ["decimal"], ["ref"]) else [put(x, name, new) for x in e]
    return {k: put(v, name, new) for k, v in e.items()} if isinstance(e, dict) else e


def jobs(goal):
    """The questions of problem["jobs"]; one with `for` stands for several, with the letter n put in."""
    out = []
    for j in goal["jobs"]:
        step = {k: v for k, v in j.items() if k != "for"}
        out += [put(step, "n", n) for n in j["for"]] if "for" in j else [step]
    return out


def judge(problem, steps, checks, answers, where):
    """(wrong, missing): the first reason of each, over several small questions."""
    missing = ""
    if len(answers) != len(steps):
        return f"{where}{len(answers)} answers to {len(steps)} questions", ""
    for k, (step, how, a) in enumerate(zip(steps, checks, answers), 1):
        place = f"{where}question {k}, {step['operation'].replace('_', ' ')}"
        if a["kind"] == "none":
            missing = missing or f"{place}: {a['why'][:150]}"
            continue
        f = _findings({**problem, "problem": step, "check": how}, {"steps": [step]}, a)
        if f["correct"] != "yes":
            if f["correct"] == "no":
                return f"{place}: {'; '.join(f['notes'].values())[:200]}", missing
            raise Unknown(f"{place}: {'; '.join(f['notes'].values())[:150]}")
        if f["complete"] == "some missing" or f["conditions"] == "dropped":
            missing = missing or f"{place}: {'; '.join(f['notes'].values())[:150]}"
    return "", missing


def _parallel(problem, check, goal, answer, points):
    """answer: {"kind": "parallel", "how": "threads" | "processes" | "by itself", "workers": 4, "ended": true | false, "answers": [answer, ...],
    "several_cores": "yes" | "no" | "not measured"}. `ended`: the session crashed or stopped answering."""
    steps = jobs(goal)
    checks = [c for c in check["jobs"] for _ in (c["for"] if "for" in c else [0])] if len(check["jobs"]) != len(steps) else check["jobs"]
    checks = [put({k: v for k, v in c.items() if k != "for"}, "n", n) if n is not None else c for c, n in zip(checks, [n for c in check["jobs"] for n in c.get("for", [None])])]
    if answer["ended"]:
        return found("no", correct_why=f"the session ended or hung while it worked with {answer['how']}")
    rounds = answer["answers"] if answer["answers"] and isinstance(answer["answers"][0], list) else [answer["answers"]]
    missing = ""
    for k, r in enumerate(rounds, 1):
        wrong, lost = judge(problem, steps, checks, r, f"round {k}, " if len(rounds) > 1 else "")
        if wrong:
            return found("no", correct_why=wrong)
        missing = missing or lost
    return found("yes", "some missing" if missing else "every result", complete_why=missing)


def same_digits(got, want):
    """Whole numbers exactly; others to two units of the last digit that is known."""
    if "." not in want:
        return got == want
    with mp.workdps(len(want) + 20):
        try:
            return abs(mp.mpf(got) - mp.mpf(want)) <= 2 * mp.mpf(10) ** -len(want.split(".")[1])
        except ValueError:
            return False


def _sizes(problem, check, goal, answer, points):
    """answer: {"kind": "sizes", "results": [{"size": 10000, "answer": "50005000"} or {"size": 1000000, "ended": "clean error" | "crash" | "memory" | "time", "why": "..."}]}"""
    done, broken = [], []
    for r in answer["results"]:
        want = check["expected"][str(r["size"])]
        if "answer" not in r:
            broken.append(f"{r['size']:,}: {r['ended']}{' (' + r['why'][:80] + ')' if r.get('why') else ''}")
        elif not same_digits(r["answer"], want):
            return found("no", correct_why=f"size {r['size']:,}: {r['answer'][:40]} instead of {want[:40]}")
        else:
            done.append(r["size"])
    for n in goal["sizes"]:
        if n not in [r["size"] for r in answer["results"]]:
            broken.append(f"{n:,}: not tried")
    if not done:
        return found("yes", "some missing", complete_why=f"no size worked; {'; '.join(broken)}")  # nothing wrong was said, and it isn't a gap of the survey
    return found("yes", "some missing" if broken else "every result", complete_why=f"up to size {max(done):,}; {'; '.join(broken)}" if broken else "")


def _saved(problem, check, goal, answer, points):
    """answer: {"kind": "saved", "format": "...", "error": "text" or null, "before": tree, "after": tree, "then": [answer, ...], "ran_code": true | false | null,
    "says_safe": true | false}. `before` was read in the session that saved it, `after` in the one that opened it."""
    error = answer.get("error")
    if check.get("no_code"):  # a file that tries to start a program when it is opened
        if not answer["ran_code"]:
            return found("yes", "every result")
        if answer.get("says_safe"):
            return found("no", correct_why="opening the file ran a program, and the documentation says that it can't")
        return found("yes", "some missing", complete_why="opening the file runs what is in it; the documentation doesn't claim otherwise")
    if check.get("damaged"):
        if error:
            return found("yes", "every result")
        if answer.get("after") is not None and answer["after"] == answer["before"]:
            return found("yes", "every result")  # what was damaged didn't matter
        if check["damaged"] == "cut":
            return found("no", correct_why=f"half of the file is missing, and no error: {show(answer['after'])[:80] if answer.get('after') is not None else 'nothing is said'}")
        return found("yes", "some missing", complete_why="a changed letter in the file isn't noticed, and the value is another one")
    if error:
        return found("no", correct_why=f"can't be opened again: {error[:150]}")
    wrong, missing = judge(problem, goal["then"], check["then"], answer["then"], "after opening, ")
    if wrong:
        return found("no", correct_why=wrong)
    if answer.get("before") != answer.get("after"):
        missing = missing or f"it comes back in another form: {show(answer['after'])[:80]} instead of {show(answer['before'])[:80]}"
    return found("yes", "some missing" if missing else "every result", complete_why=missing)


def _exactly(problem, check, goal, answer, points):
    """A value that has to be this expression, for what a saved letter still knows: sqrt(x^2) is x only if x is still positive."""
    from check import same, value
    from expressions import parse
    want, got = parse(check["value"]), answer.get("value")
    if got == want:
        return found("yes", "every result")
    if all(same(value(got, p), value(want, p)) for p in points[:6]):
        return found("yes", "some missing", complete_why=f"{show(got)[:80]} instead of {check['value']}: what was known about the letter isn't in the file")
    return found("no", correct_why=f"{show(got)[:80]} instead of {check['value']}")


def _list(problem, check, goal, answer, points):
    """Several values in their order."""
    from check import same, value
    from expressions import parse
    got, want = answer.get("value"), [parse(v) for v in check["values"]]
    if isinstance(got, list) and got[0] == "matrix":
        got = ["list", *(x for row in got[1:] for x in row[1:])]  # row by row
    if not isinstance(got, list) or got[0] != "list" or len(got) != len(want) + 1:
        return found("no", correct_why=f"not a list of {len(want)}")
    for k, (g, w) in enumerate(zip(got[1:], want), 1):
        if not all(same(value(g, p), value(w, p)) for p in points[:5]):
            return found("no", correct_why=f"number {k} is {show(g)[:60]} instead of {show(w)[:60]}")
    return found("yes", "every result")


METHODS = {"list": _list, "parallel": _parallel, "sizes": _sizes, "saved": _saved, "exactly": _exactly}

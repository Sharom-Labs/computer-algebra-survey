"""What has passed already, so that only what changed is tested again. It is kept in .cache/, which isn't in the repository.

Each entry is a hash over everything that the result depends on: the code that decides, and the record or the answer itself. If any of it
changes, the hash is a new one and the test runs again. Only what passed is remembered. `check --all` starts from nothing.
"""
import hashlib
import json
import multiprocessing
import os
import platform
import re
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from importlib.metadata import version
from pathlib import Path


def code_hash(*paths, extra=""):
    """The code that decides, with the versions of Python and of what it uses."""
    total = hashlib.sha256(f"{platform.python_version()} {platform.machine()} {version('mpmath')} {version('jsonschema')} {extra}".encode())
    for p in sorted(paths):
        total.update(f"\n{p.name} ".encode() + hashlib.sha256(p.read_bytes()).digest())
    return total.hexdigest()


CHECKER = Path(__file__).parents[1] / "checker"
# Heads of checker/kinds/ that the other files of the checker write too. Each matters only to a record or answer that has the head itself.
SAID_OUTSIDE = {"hurwitz_zeta", "iff", "implies", "partial", "has_derivative", "has_integral", "has_limit"}
WRITTEN = {"zeta": "hurwitz_zeta", "∂": "partial"}  # what checker/expressions.py reads as such a head under another name


def quoted(text):
    return set(re.findall(r"""["'](\w+)["']""", text))


def called(text):
    """The kinds of checks that a file calls by name."""
    return set(re.findall(r"""METHODS\[["'](\w+)["']\]""", text))


class Deciding:
    """The code that decides about one record or answer: everything except the files of checker/kinds/ whose heads it doesn't contain and
    whose checks it doesn't use. So a change in one of these files repeats only what it can reach."""

    def __init__(self, *more, extra=""):
        import extend
        self.always = code_hash(*(p for p in CHECKER.rglob("*.py") if p.parent.name != "kinds"), *more, extra=extra)
        paths = {p.stem: p for p in (CHECKER / "kinds").glob("*.py")}
        said = {a: p.read_text() for a, p in paths.items()}
        direct = {a: {a, *(b for b, (heads, checks) in extend.NAMES.items() if heads & quoted(text) or checks & called(text))} for a, text in said.items()}
        self.names, self.files = extend.NAMES, {}
        for a in paths:
            reached = {a}
            while further := set().union(*(direct[x] for x in reached)) - reached:
                reached |= further
            self.files[a] = code_hash(*(paths[x] for x in reached))

    def about(self, *parts):
        text = json.dumps(parts, ensure_ascii=False)
        words = set(re.findall(r"\w+|∂", text))
        words |= {head for sign, head in WRITTEN.items() if sign in words}
        checks = set(re.findall(r'"method": "(\w+)"', text)) | ({"recurrence"} if "solve_recurrence" in text else set())
        return [self.always, *(self.files[a] for a, (heads, kinds) in sorted(self.names.items()) if checks & kinds or words & heads)]


def names_outside():
    """What the rest of the checker takes from checker/kinds/, and `about` doesn't know of."""
    import extend
    texts = [p.read_text() for p in CHECKER.glob("*.py")]
    heads, checks = (set().union(*map(f, texts)) for f in (quoted, called))
    return [f"checker/ uses {n} of checker/kinds/{a}.py: see Deciding in tests/remembered.py" for a, (h, c) in extend.NAMES.items() for n in sorted(h & heads - SAID_OUTSIDE | c & checks - {"recurrence"})]


def key(code, *parts):
    return hashlib.sha256(json.dumps([code, *parts], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:32]


class Remembered:
    def __init__(self, path, forget=False):
        self.path, self.passed, self.seen = path, {}, {}
        if path.exists() and not forget:
            try:
                self.passed = json.loads(path.read_text())
            except ValueError:
                pass  # half written: everything is tested again

    def get(self, k):
        """What was kept for it, or None."""
        if (found := self.passed.get(k)) is not None:
            self.seen[k] = found
        return found

    def add(self, k, value):
        self.seen[k] = value

    def save(self, whole=True):
        """What wasn't asked for any more is dropped, unless only a part was looked at."""
        self.path.parent.mkdir(exist_ok=True)
        part = self.path.with_name(f"{self.path.name}.{os.getpid()}")
        part.write_text(json.dumps(self.seen if whole else {**self.passed, **self.seen}))
        part.replace(self.path)


def in_parallel(function, tasks, jobs, what):
    """Yields function(task) as each is done, in no fixed order. One process if there is little to do."""
    if jobs < 2 or len(tasks) < 2:
        yield from map(function, tasks)
        return
    with ProcessPoolExecutor(min(jobs, len(tasks)), mp_context=multiprocessing.get_context("spawn")) as pool:
        waiting = [pool.submit(function, t) for t in tasks]
        for n, done in enumerate(as_completed(waiting), 1):
            if sys.stderr.isatty():
                print(f"\r{what}: {n} of {len(tasks)} parts ", end="" if n < len(tasks) else "\n", file=sys.stderr, flush=True)
            yield done.result()


def parts(items, size):
    return [items[i:i + size] for i in range(0, len(items), size)]

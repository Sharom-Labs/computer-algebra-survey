"""What has passed already, so that only what changed is tested again. It is kept in .cache/, which isn't in the repository.

Each entry is a hash over everything that the result depends on: the code that decides, and the record or the answer itself. If any of it
changes, the hash is a new one and the test runs again. Only what passed is remembered. `check --all` starts from nothing.
"""
import hashlib
import json
import multiprocessing
import os
import platform
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from importlib.metadata import version


def code_hash(*paths, extra=""):
    """The code that decides, with the versions of Python and of what it uses."""
    total = hashlib.sha256(f"{platform.python_version()} {platform.machine()} {version('mpmath')} {version('jsonschema')} {extra}".encode())
    for p in sorted(paths):
        total.update(f"\n{p.name} ".encode() + hashlib.sha256(p.read_bytes()).digest())
    return total.hexdigest()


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

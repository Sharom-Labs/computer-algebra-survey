"""Further functions and operations of an adapter: one file per area of mathematics in the folder `areas` beside the adapter.

Each file may define the tables that the adapter names. In a table of operations, several files may have the same operation:
they are asked in turn, and one that returns None leaves the step to the next, and at last to the adapter's own code.
"""
import importlib.util
import linecache
from pathlib import Path


class NotOffered(Exception):
    """The system has no such ability, and we made sure of it: NotOffered("what", "where we read it"). Only this counts against a system.
    A call that is merely missing here is a gap of the survey: raise NotImplementedError("what") for that."""

    def __init__(self, what, where):
        super().__init__(f"not offered: {what} [{where}]")


def why_none(error):
    """What to write down for an error: our gap, a confirmed lack, or the system's own statement that it can't."""
    if isinstance(error, NotOffered):
        return str(error)[:300]
    if isinstance(error, NotImplementedError):
        last = error.__traceback__
        while last.tb_next:
            last = last.tb_next
        code = last.tb_frame.f_code.co_filename
        ours = "/systems/" in code and "site-packages" not in code and "raise" in linecache.getline(code, last.tb_lineno)
        return (f"not supported yet: {error}" if ours else f"can't decide: {error}")[:300]
    if type(error).__name__ == "Unreadable":  # our reader's own error
        return f"not supported yet: can't read the answer: {error}"[:300]
    return f"{type(error).__name__}: {error}"[:300]


def load(folder, tables, operations=()):
    """({table: {name: entry}}, {table: {name: [function, ...]}}, [module, ...])"""
    single, several, modules = {t: {} for t in tables}, {t: {} for t in operations}, []
    for path in sorted(Path(folder).glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"area_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        modules.append(module)
        for t in tables:
            for name, entry in getattr(module, t, {}).items():
                if name in single[t]:
                    raise SystemExit(f"{path}: {t} has {name} already")
                single[t][name] = entry
        for t in operations:
            for name, function in getattr(module, t, {}).items():
                several[t].setdefault(name, []).append(function)
    return single, several, modules


def first(functions, *arguments):
    """The first answer that isn't None."""
    for f in functions:
        answer = f(*arguments)
        if answer is not None:
            return answer
    return None

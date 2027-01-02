"""Further functions and operations of an adapter: one file per area of mathematics in the folder `areas` beside the adapter.

Each file may define the tables that the adapter names. In a table of operations, several files may have the same operation:
they are asked in turn, and one that returns None leaves the step to the next, and at last to the adapter's own code.
"""
import importlib.util
from pathlib import Path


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

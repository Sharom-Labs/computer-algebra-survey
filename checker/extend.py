"""Further heads and kinds of checks, one file per area in checker/kinds/. Each file may define

    HEADS = {"name": (least, most, function)}   arguments allowed, and the numeric value from the values of the arguments
    METHODS = {"name": function}                function(problem, check, goal, answer, points) -> found(...), see check.py
"""
import importlib.util
from pathlib import Path

import check
import evaluate
import expressions


NAMES = {}  # file of checker/kinds/ -> (the heads that it defines, the kinds of checks)


def load(folder):
    for path in sorted(Path(folder).glob("*.py")):
        spec = importlib.util.spec_from_file_location(f"kinds_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        NAMES[path.stem] = set(getattr(module, "HEADS", {})), set(getattr(module, "METHODS", {}))
        for name, (least, most, function) in getattr(module, "HEADS", {}).items():
            if name in expressions.HEADS:
                raise SystemExit(f"{path.name}: the head {name} exists already")
            expressions.HEADS[name] = (least, most)
            evaluate.F[name] = function
        for name, function in getattr(module, "METHODS", {}).items():
            if name in check.METHODS:
                raise SystemExit(f"{path.name}: the check {name} exists already")
            check.METHODS[name] = function


load(Path(__file__).parent / "kinds")

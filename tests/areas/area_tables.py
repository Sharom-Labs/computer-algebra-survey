"""Two area files of one system must not define the same name: the system would stop before its first problem.

The files are only read, not loaded, because most of them need their system."""
import ast
from pathlib import Path

ONE_ENTRY = {"systems/mathematica/areas": ("HEADS", "WRITE", "READ"), "systems/shared/areas": ("HEADS", "READ"), "systems/verin/areas": ("HEADS", "READ"),
             "systems/maxima/areas": ("HEADS", "WRITE", "READ"), "systems/fricas/areas": ("HEADS", "WRITE", "READ"),
             "checker/kinds": ("HEADS", "METHODS")}


def names(path):
    """{table: [name, ...]} as far as the names are written out"""
    found = {}
    for node in ast.parse(path.read_text()).body:
        targets = [t for t in getattr(node, "targets", []) if isinstance(t, ast.Name)]
        value = getattr(node, "value", None)
        if targets and isinstance(value, ast.Dict):
            found[targets[0].id] = [k.value for k in value.keys if isinstance(k, ast.Constant)]
        call = value if isinstance(node, ast.Expr) and isinstance(value, ast.Call) else None
        if call and isinstance(call.func, ast.Attribute) and call.func.attr == "update" and isinstance(call.func.value, ast.Name) and call.args and isinstance(call.args[0], ast.Dict):
            found.setdefault(call.func.value.id, []).extend(k.value for k in call.args[0].keys if isinstance(k, ast.Constant))
    return found


def clashes(root):
    for folder, tables in ONE_ENTRY.items():
        seen = {}
        for path in sorted((root / folder).glob("*.py")):
            for table, entries in names(path).items():
                for name in entries if table in tables else ():
                    first = seen.setdefault((table, name), path.name)
                    if first != path.name:
                        yield f"{folder}: {first} and {path.name} both define {name} in {table}; remove one"


def faults():
    return list(clashes(Path(__file__).parents[2]))

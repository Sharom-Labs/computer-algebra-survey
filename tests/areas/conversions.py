"""The conversions of the systems that have one process per problem, each in a process of its own: every adapter calls its module `convert`."""
import subprocess
import sys
from pathlib import Path


def faults():
    out = []
    for test in sorted(Path(__file__).resolve().parent.parent.glob("*_conversion.py")):
        if test.name != "mathematica_conversion.py":  # records_and_checker.py has that one
            r = subprocess.run([sys.executable, "-B", str(test)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
            if r.returncode:
                out += [f"{test.name}: {line}" for line in (r.stdout or r.stderr).splitlines()]
    return out

"""sympy-Bela: ordinary SymPy code after `import sympy_bela.auto`."""
from importlib.metadata import version

import sympy_bela.auto  # noqa: F401  (must come before sympy)
from sympy_interface import SymPyInterface
from worker import main


class Bela(SymPyInterface):
    version = version("sympy-bela")


if __name__ == "__main__":
    main(Bela)

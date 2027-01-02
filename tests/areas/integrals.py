"""The number of an integral whose function has corners."""
import mpmath as mp
from evaluate import value
from expressions import parse


def faults():
    cases = {"integral(sqrt(1 - cos(t)), t, 0, 8*pi)": 16 * mp.sqrt(2), "integral(abs(t - 1/3), t, 0, 1)": mp.mpf(5) / 18, "integral(exp(-t^2), t, 0, oo)": mp.sqrt(mp.pi) / 2}
    return [f"{text} has the number {got}" for text, want in cases.items() if abs((got := value(parse(text), {})) - want) > 1e-9]

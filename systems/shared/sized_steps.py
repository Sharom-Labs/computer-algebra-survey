"""Interrupted calculations come in sizes. `sized(problem, n)` is the calculation for one size, written out, so that every adapter gets the same step.

In a record, problem["long"] is an ordinary step in which the letter n is the size, or has one of these fields:
  size_matrix  text in p and q: the n by n matrix with this entry in row p and column q becomes `of`
  size_sum     text in k: the sum of it for k = 1 to n, written out, becomes `of`
  size_semiprime, size_n, size_digits   `of` is a product of two primes with n digits; `of` is n; `digits` is [n]
"""
import random

from expressions import parse


def put(e, name, new):
    if e == name:
        return new
    return [e[0], *(put(x, name, new) for x in e[1:])] if isinstance(e, list) and e[0] not in ("const", "decimal", "ref") else e


def is_prime(n):
    if n < 2 or any(n % p == 0 for p in (2, 3, 5, 7, 11, 13) if n != p):
        return False
    d, s = n - 1, 0
    while d % 2 == 0:
        d, s = d // 2, s + 1
    for a in random.Random(n).sample(range(2, min(n - 1, 10**9)), 40 if n > 100 else 1):
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def next_prime(n):
    while not is_prime(n):
        n += 1
    return n


def semiprime(digits):
    """Two primes of about the same length; always the same number for the same size."""
    r, half = random.Random(digits), digits // 2
    while True:
        n = next_prime(r.randrange(10 ** (half - 1), 10**half)) * next_prime(r.randrange(10 ** (digits - half - 1), 10 ** (digits - half)))
        if len(str(n)) == digits:
            return n


def sized(problem, n):
    step = {"name": "long"}
    for k, v in problem["long"].items():
        if k == "size_matrix":
            step["of"] = ["matrix", *(["list", *(put(put(v, "p", p), "q", q) for q in range(1, n + 1))] for p in range(1, n + 1))]
        elif k == "size_sum":
            step["of"] = ["add", *(put(v, "k", k_) for k_ in range(1, n + 1))]
        elif k == "size_semiprime":
            step["of"] = semiprime(n)
        elif k == "size_n":
            step["of"] = n
        elif k == "size_digits":
            step["digits"] = [n]
        elif k in ("operation", "variable"):
            step[k] = v
        else:
            step[k] = put(v, "n", n)
    return step

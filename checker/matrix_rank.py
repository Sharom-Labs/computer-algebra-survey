"""The rank of a numeric matrix, for the checks that count vectors or constants."""
import mpmath as mp


def rank(m, tolerance=mp.mpf(10) ** -15):
    if not m.rows or not m.cols:
        return 0
    s = mp.svd_c(mp.matrix(m), compute_uv=False) if m.rows >= m.cols else mp.svd_c(mp.matrix(m).T, compute_uv=False)
    big = max(s)
    return sum(1 for x in s if x > tolerance * (1 + big))

"""Small statistics helpers: Wilson interval, exact McNemar, paired bootstrap."""

from __future__ import annotations

import math
import random


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    """Return (rate, low, high) for k passes out of n attempts."""
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return p, max(0.0, center - half), min(1.0, center + half)


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value from the discordant pairs (b, c)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n)
    return min(1.0, 2.0 * tail)


def paired_bootstrap(
    a: list[int], b: list[int], n_boot: int = 10000, seed: int = 0, alpha: float = 0.05
) -> tuple[float, float, float, float]:
    """Paired bootstrap over (a, b) 0/1 outcomes.

    Returns (delta = mean(b) - mean(a), low, high, p_two_sided), where the
    p-value is the share of resamples whose delta has the opposite sign.
    """
    n = len(a)
    if n == 0 or n != len(b):
        return 0.0, 0.0, 0.0, 1.0
    rng = random.Random(seed)
    diffs = []
    for _ in range(n_boot):
        s = 0
        for _ in range(n):
            j = rng.randrange(n)
            s += b[j] - a[j]
        diffs.append(s / n)
    diffs.sort()
    delta = sum(b) / n - sum(a) / n
    lo = diffs[int(alpha / 2 * n_boot)]
    hi = diffs[min(n_boot - 1, int((1 - alpha / 2) * n_boot))]
    if delta == 0:
        p = 1.0
    elif delta > 0:
        p = sum(1 for d in diffs if d <= 0) / n_boot
    else:
        p = sum(1 for d in diffs if d >= 0) / n_boot
    return delta, lo, hi, min(1.0, 2 * p)

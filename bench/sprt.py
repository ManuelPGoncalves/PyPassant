"""Match statistics from game pairs: Elo with a confidence interval, and a
pentanomial GSPRT (the test Fishtest and darwin-chess use) for "is new better
than old by at least elo1?".

A pair is two games on the same opening with colors swapped, so its score is
one of 0, 0.5, 1, 1.5, 2. Counting pairs (not games) cancels most of the
opening's bias and gives honest error bars.
"""

from __future__ import annotations

import math

PAIR_SCORES = (0.0, 0.25, 0.5, 0.75, 1.0)  # pair score / 2


def expected_score(elo: float) -> float:
    return 1.0 / (1.0 + 10 ** (-elo / 400.0))


def elo_from_score(score: float) -> float | None:
    """Elo difference for an expected score; None when the score is 0 or 1
    (a perfect result says "much stronger", not by how much)."""
    if score <= 0.0 or score >= 1.0:
        return None
    return -400.0 * math.log10(1.0 / score - 1.0)


def _round(x: float | None) -> float | None:
    return None if x is None else round(x, 1)


def _moments(penta: list[float]) -> tuple[float, float, float]:
    n = sum(penta)
    mu = sum(c * x for c, x in zip(penta, PAIR_SCORES, strict=True)) / n
    var = sum(c * (x - mu) ** 2 for c, x in zip(penta, PAIR_SCORES, strict=True)) / n
    return n, mu, var


def stats(
    penta: list[int],
    elo0: float = 0.0,
    elo1: float = 10.0,
    alpha: float = 0.05,
    beta: float = 0.05,
) -> dict:
    """`penta` counts pairs scoring 0, 0.5, 1, 1.5, 2 (from engine 1's side)."""
    pairs = sum(penta)
    lower = math.log(beta / (1 - alpha))
    upper = math.log((1 - beta) / alpha)
    out = {
        "pairs": pairs,
        "games": 2 * pairs,
        "pentanomial": list(penta),
        "llr_bounds": [round(lower, 3), round(upper, 3)],
        "elo0": elo0,
        "elo1": elo1,
    }
    if pairs == 0:
        return out | {"score": None, "elo": None, "elo_95": None, "llr": 0.0, "sprt": "running"}

    _, mu, var = _moments([float(c) for c in penta])
    se = math.sqrt(var / pairs)
    out["score"] = round(mu, 4)
    out["elo"] = _round(elo_from_score(mu))
    out["elo_95"] = [
        _round(elo_from_score(mu - 1.96 * se)),
        _round(elo_from_score(mu + 1.96 * se)),
    ]

    # GSPRT, normal approximation (Van den Bergh). Half a pseudo-pair in every
    # bin is a conservative prior: with few pairs, or when every pair so far had
    # the same result, it keeps the variance honest instead of near zero.
    _, mu_r, var_r = _moments([c + 0.5 for c in penta])
    s0, s1 = expected_score(elo0), expected_score(elo1)
    llr = pairs * (s1 - s0) * (2 * mu_r - s0 - s1) / (2 * var_r)
    out["llr"] = round(llr, 3)
    out["sprt"] = "H1 (accept)" if llr >= upper else "H0 (reject)" if llr <= lower else "running"
    return out

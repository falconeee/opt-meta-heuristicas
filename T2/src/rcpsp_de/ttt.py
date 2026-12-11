"""Time-to-target plots (Aiex, Resende & Ribeiro, 2007).

Given N independent runs that stop as soon as a solution at least as good as the target is
found, the i-th smallest time t_(i) is associated with the probability p_i = (i - 1/2) / N.
The empirical distribution is compared with a shifted exponential
F(t) = 1 - exp(-(t - mu) / lambda), whose parameters are estimated from the Q-Q plot line that
passes through the first and third quartiles.
"""

from __future__ import annotations

import numpy as np


def ttt_points(times) -> tuple[np.ndarray, np.ndarray]:
    t = np.sort(np.asarray(times, dtype=float))
    n = len(t)
    p = (np.arange(1, n + 1) - 0.5) / n
    return t, p


def theoretical_quantiles(p: np.ndarray) -> np.ndarray:
    """Quantiles of the unit exponential distribution."""
    return -np.log(1.0 - p)


def fit_shifted_exponential(times) -> tuple[float, float]:
    """Estimate (mu, lambda) from the line through the 1st and 3rd quartiles of the Q-Q plot."""
    t, p = ttt_points(times)
    z = theoretical_quantiles(p)
    n = len(t)
    q1, q3 = int(0.25 * n), int(0.75 * n)
    lam = (t[q3] - t[q1]) / (z[q3] - z[q1])
    mu = t[q1] - lam * z[q1]
    return float(mu), float(lam)


def shifted_exponential_cdf(t, mu: float, lam: float) -> np.ndarray:
    t = np.asarray(t, dtype=float)
    return np.where(t < mu, 0.0, 1.0 - np.exp(-(t - mu) / lam))

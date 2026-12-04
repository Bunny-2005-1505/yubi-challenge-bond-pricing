"""Price elasticity of demand from observed (price, quantity) pairs (RFQ fills / order book).

Constant-elasticity model ln q = a + e ln p fitted by OLS. e < -1 => elastic: a price cut raises
revenue p*q. Returns a 95% CI so callers can see when the estimate is not significant.
"""
from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np


@dataclass(frozen=True)
class Elasticity:
    e: float
    stderr: float
    ci95: tuple
    r2: float
    n: int
    elastic: bool          # |e| > 1 with CI excluding -1 on the elastic side


def arc_elasticity(p0: float, q0: float, p1: float, q1: float) -> float:
    """Midpoint (arc) elasticity, symmetric in the two points."""
    if min(p0, q0, p1, q1) <= 0 or p0 == p1:
        raise ValueError("need positive, distinct prices and positive quantities")
    return ((q1 - q0) / ((q1 + q0) / 2)) / ((p1 - p0) / ((p1 + p0) / 2))


def fit_elasticity(prices: Sequence[float], quantities: Sequence[float]) -> Elasticity:
    p, q = np.asarray(prices, float), np.asarray(quantities, float)
    if p.shape != q.shape or p.size < 3:
        raise ValueError("need >= 3 matched observations")
    if np.any(p <= 0) or np.any(q <= 0):
        raise ValueError("prices and quantities must be positive")
    x, y = np.log(p), np.log(q)
    if np.ptp(x) == 0:
        raise ValueError("no price variation: elasticity not identified")
    xm, ym = x.mean(), y.mean()
    sxx = ((x - xm) ** 2).sum()
    e = ((x - xm) * (y - ym)).sum() / sxx
    a = ym - e * xm
    resid = y - (a + e * x)
    n = p.size
    sse = (resid ** 2).sum()
    se = math.sqrt(sse / (n - 2) / sxx)
    tcrit = 1.96 if n > 30 else _t975(n - 2)
    ci = (e - tcrit * se, e + tcrit * se)
    sst = ((y - ym) ** 2).sum()
    r2 = 1.0 - sse / sst if sst > 0 else 1.0
    return Elasticity(float(e), float(se), (float(ci[0]), float(ci[1])), float(r2), n, bool(ci[1] < -1.0))


def _t975(df: int) -> float:
    table = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306,
             9: 2.262, 10: 2.228, 12: 2.179, 15: 2.131, 20: 2.086, 25: 2.060, 30: 2.042}
    keys = sorted(table)
    for k in keys:
        if df <= k:
            return table[k]
    return 1.96

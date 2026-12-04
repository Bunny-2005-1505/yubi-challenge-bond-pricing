"""Market data: zero curve with log-linear discount-factor interpolation + spread pricing."""
from __future__ import annotations
import math
from bisect import bisect_left
from typing import Sequence

from .pricing import CompiledBond


class ZeroCurve:
    """Continuously-compounded zero rates at pillar tenors (years)."""

    def __init__(self, tenors: Sequence[float], zeros: Sequence[float]):
        if len(tenors) != len(zeros) or len(tenors) < 1:
            raise ValueError("tenors/zeros must be same non-zero length")
        if any(b <= a for a, b in zip(tenors, tenors[1:])) or tenors[0] <= 0:
            raise ValueError("tenors must be positive and strictly increasing")
        self.t = list(tenors)
        self.ln_df = [-r * t for r, t in zip(zeros, tenors)]

    def df(self, t: float) -> float:
        if t <= 0:
            return 1.0
        if t <= self.t[0]:                       # flat-zero extrapolation to the left
            return math.exp(self.ln_df[0] * t / self.t[0])
        if t >= self.t[-1]:                      # flat-zero extrapolation to the right
            return math.exp(self.ln_df[-1] * t / self.t[-1])
        i = bisect_left(self.t, t)
        t0, t1 = self.t[i - 1], self.t[i]
        w = (t - t0) / (t1 - t0)
        return math.exp(self.ln_df[i - 1] * (1 - w) + self.ln_df[i] * w)


def price_from_curve(cb: CompiledBond, curve: ZeroCurve, spread: float = 0.0):
    """Returns (clean, dirty). Spread is a continuously-compounded z-spread."""
    dirty = sum(cf * curve.df(t) * math.exp(-spread * t) for cf, t in zip(cb.flows, cb.year_times))
    return dirty - cb.accrued, dirty


def z_spread(cb: CompiledBond, curve: ZeroCurve, clean: float, tol: float = 1e-12) -> float:
    lo, hi = -0.5, 5.0
    target = clean + cb.accrued
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        p = price_from_curve(cb, curve, mid)[1]
        if p > target:
            lo = mid
        else:
            hi = mid
        if hi - lo < tol:
            break
    return 0.5 * (lo + hi)

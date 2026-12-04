"""Scalar pricing core: settlement-date compilation, price<->yield, risk measures.

Street convention: P_dirty = sum_i CF_i / (1 + y/f)^(w + i), w = fraction of the
current coupon period remaining at settlement. Clean = dirty - accrued.
"""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from typing import List, Tuple

import numpy as np

from .bond import Bond, Period
from .calendar_utils import Calendar
from .daycount import year_fraction


MIN_YIELD = -0.5   # supported yield domain lower bound (keeps 1+y/f well away from 0)


@dataclass(frozen=True)
class CompiledBond:
    """Bond reduced to numeric arrays for a given settlement date (per 100 face)."""
    times: Tuple[float, ...]     # exponent in coupon periods
    flows: Tuple[float, ...]
    accrued: float
    freq: int                    # compounding frequency used for the yield (>=1)
    year_times: Tuple[float, ...]  # time in years (for curve pricing)


def compile_bond(bond: Bond, settle: date, cal: Calendar = Calendar()) -> CompiledBond:
    if settle >= bond.maturity:
        raise ValueError("settlement is on/after maturity: bond has no remaining cash flows")
    if settle < bond.issue_date:
        raise ValueError("settlement before issue date")
    periods: List[Period] = [p for p in bond.schedule(cal) if p.end > settle]
    first = periods[0]
    f = bond.frequency if bond.frequency else 1

    if bond.frequency == 0:
        t_years = year_fraction(bond.day_count, settle, bond.maturity)
        return CompiledBond((t_years,), (bond.redemption,), 0.0, 1, (t_years,))

    elapsed = (settle - first.start).days / (first.end - first.start).days   # fraction of period elapsed
    if bond.day_count not in ("ACT/ACT ICMA",):
        denom = year_fraction(bond.day_count, first.start, first.end)
        elapsed = year_fraction(bond.day_count, first.start, settle) / denom
    accrued = first.coupon * elapsed
    w = 1.0 - elapsed
    times = tuple(w + i for i in range(len(periods)))
    flows = [p.coupon for p in periods]
    flows[-1] += bond.redemption
    ytimes = tuple(year_fraction(bond.day_count, settle, p.end) for p in periods)
    return CompiledBond(times, tuple(flows), accrued, f, ytimes)


def dirty_price(cb: CompiledBond, y: float) -> float:
    base = 1.0 + y / cb.freq
    if base <= 0:
        raise ValueError("yield too negative: 1 + y/f <= 0")
    return float(sum(cf * base ** (-t) for cf, t in zip(cb.flows, cb.times)))


def price_from_yield(cb: CompiledBond, y: float) -> Tuple[float, float]:
    """Returns (clean, dirty)."""
    d = dirty_price(cb, y)
    return d - cb.accrued, d


def _dprice(cb: CompiledBond, y: float) -> float:
    base = 1.0 + y / cb.freq
    return float(sum(-cf * t / cb.freq * base ** (-t - 1) for cf, t in zip(cb.flows, cb.times)))


def yield_from_price(cb: CompiledBond, clean: float, tol: float = 1e-13, max_iter: int = 200) -> float:
    """Safeguarded Newton (bisection fallback). Price is strictly decreasing and convex
    in y on (-f, inf), so the root is unique; we bracket it and never leave the bracket."""
    if clean <= 0:
        raise ValueError("price must be positive")
    target = clean + cb.accrued
    lo, hi = MIN_YIELD, 1.0
    while dirty_price(cb, hi) > target:       # expand upper bracket
        hi *= 2.0
        if hi > 1e6:
            raise ValueError("price implies unbounded yield")
    if dirty_price(cb, lo) < target:
        raise ValueError(f"price above maximum attainable (implied yield < {MIN_YIELD:.0%})")
    y = min(max(0.05, lo + 1e-6), hi)
    for _ in range(max_iter):
        f = dirty_price(cb, y) - target
        if abs(f) < tol * max(1.0, target):
            return y
        if f > 0:
            lo = y
        else:
            hi = y
        step = y - f / _dprice(cb, y)
        y = step if lo < step < hi else 0.5 * (lo + hi)
    return y


@dataclass(frozen=True)
class Analytics:
    clean: float
    dirty: float
    accrued: float
    macaulay: float
    modified: float
    convexity: float
    dv01: float                 # price change per 1bp (per 100 face), positive number
    yield_elasticity: float     # (dP/P)/(dy/y) = -D_mod * y


def analytics(cb: CompiledBond, y: float) -> Analytics:
    base = 1.0 + y / cb.freq
    P = dirty_price(cb, y)
    s1 = sum(cf * t * base ** (-t) for cf, t in zip(cb.flows, cb.times))
    s2 = sum(cf * t * (t + 1) * base ** (-t - 2) for cf, t in zip(cb.flows, cb.times))
    mac = s1 / P / cb.freq
    mod = mac / base
    conv = s2 / P / cb.freq ** 2
    return Analytics(P - cb.accrued, P, cb.accrued, mac, mod, conv,
                     mod * P * 1e-4, -mod * y)


def settlement_date(trade: date, lag: int, cal: Calendar) -> date:
    return cal.add_business_days(trade, lag)

"""Vectorised engine: many bonds x many yields per call.

Layout is CSR (flat arrays + per-bond offsets), NOT a padded (N, K) matrix: one 30y monthly bond has
360 cash flows while the median has ~20, so padding wastes >10x work. Per-bond sums use
np.add.reduceat, which accumulates each segment sequentially => fixed reduction order => deterministic.
"""
from __future__ import annotations
from datetime import date
from typing import Sequence

import numpy as np

from .bond import Bond
from .calendar_utils import Calendar
from .pricing import compile_bond, MIN_YIELD


class BondBatch:
    def __init__(self, bonds: Sequence[Bond], settle: date, cal: Calendar = Calendar()):
        cbs = [compile_bond(b, settle, cal) for b in bonds]
        self.n = len(cbs)
        lens = np.array([len(c.times) for c in cbs])
        self.offsets = np.concatenate(([0], np.cumsum(lens)[:-1]))
        self.owner = np.repeat(np.arange(self.n), lens)
        self.times = np.fromiter((t for c in cbs for t in c.times), float, lens.sum())
        self.flows = np.fromiter((f for c in cbs for f in c.flows), float, lens.sum())
        self.accrued = np.array([c.accrued for c in cbs])
        self.freq = np.array([c.freq for c in cbs], dtype=float)
        self.n_cashflows = int(lens.sum())

    def _sum(self, x: np.ndarray) -> np.ndarray:
        return np.add.reduceat(x, self.offsets)

    def _base(self, y) -> np.ndarray:
        base = 1.0 + np.asarray(y, dtype=float) / self.freq
        if np.any(base <= 0):
            raise ValueError("yield too negative for some bond")
        return base

    def dirty(self, y) -> np.ndarray:
        base = self._base(y)
        return self._sum(self.flows * base[self.owner] ** (-self.times))

    def clean(self, y) -> np.ndarray:
        return self.dirty(y) - self.accrued

    def modified_duration(self, y) -> np.ndarray:
        base = self._base(y)
        disc = base[self.owner] ** (-self.times)
        P = self._sum(self.flows * disc)
        return self._sum(self.flows * self.times * disc) / P / self.freq / base

    def implied_yield(self, clean, tol: float = 1e-12, max_iter: int = 100) -> np.ndarray:
        """Vectorised safeguarded Newton with per-bond bracketing (never leaves [lo, hi])."""
        target = np.asarray(clean, dtype=float) + self.accrued
        lo = np.full(self.n, MIN_YIELD)
        hi = np.full(self.n, 1.0)
        for _ in range(40):
            bad = self.dirty(hi) > target
            if not bad.any():
                break
            hi = np.where(bad, hi * 2.0, hi)
        if np.any(self.dirty(lo) < target):
            raise ValueError("some prices exceed the maximum attainable at the minimum supported yield")
        y = np.full(self.n, 0.05)
        for _ in range(max_iter):
            base = 1.0 + y / self.freq
            disc = base[self.owner] ** (-self.times)
            P = self._sum(self.flows * disc)
            f = P - target
            if np.all(np.abs(f) < tol * np.maximum(1.0, target)):
                break
            dP = -self._sum(self.flows * self.times * disc) / self.freq / base
            lo = np.where(f > 0, y, lo)
            hi = np.where(f > 0, hi, y)
            step = y - f / dP
            y = np.where((step > lo) & (step < hi), step, 0.5 * (lo + hi))
        return y

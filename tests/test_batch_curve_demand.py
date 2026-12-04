import random
from datetime import date
import numpy as np
import pytest
from bondengine.bond import Bond
from bondengine.batch import BondBatch
from bondengine.pricing import compile_bond, price_from_yield, yield_from_price, analytics
from bondengine.curve import ZeroCurve, price_from_curve, z_spread
from bondengine.demand import fit_elasticity, arc_elasticity

SETTLE = date(2025, 6, 10)

def _bonds(n, seed=3):
    r = random.Random(seed); out = []
    for _ in range(n):
        out.append(Bond(date(2019, r.randint(1,12), r.randint(1,28)),
                        date(r.randint(2027,2045), r.randint(1,12), r.randint(1,28)),
                        r.uniform(0,0.12), r.choice([1,2,4,12]),
                        r.choice(["30/360","ACT/360","ACT/365F","ACT/ACT ISDA","30E/360","ACT/ACT ICMA"])))
    return out

def test_batch_matches_scalar():
    bonds = _bonds(300); ys = np.random.default_rng(1).uniform(-0.01, 0.25, 300)
    bb = BondBatch(bonds, SETTLE)
    got = bb.dirty(ys)
    for i, b in enumerate(bonds):
        ref = price_from_yield(compile_bond(b, SETTLE), float(ys[i]))[1]
        assert got[i] == pytest.approx(ref, rel=1e-13)

def test_batch_duration_matches_scalar():
    bonds = _bonds(100); ys = np.full(100, 0.06); bb = BondBatch(bonds, SETTLE)
    got = bb.modified_duration(ys)
    for i, b in enumerate(bonds):
        assert got[i] == pytest.approx(analytics(compile_bond(b, SETTLE), 0.06).modified, rel=1e-12)

def test_batch_yield_roundtrip():
    bonds = _bonds(500); ys = np.random.default_rng(2).uniform(-0.01, 0.3, 500)
    bb = BondBatch(bonds, SETTLE)
    assert np.max(np.abs(bb.implied_yield(bb.clean(ys)) - ys)) < 1e-8

def test_batch_deterministic():
    bb = BondBatch(_bonds(200), SETTLE); ys = np.full(200, 0.05)
    assert bb.dirty(ys).tobytes() == bb.dirty(ys).tobytes()

def test_batch_rejects_negative_base():
    bb = BondBatch(_bonds(5), SETTLE)
    with pytest.raises(ValueError): bb.dirty(np.full(5, -5.0))

def test_curve_flat_equals_closed_form():
    b = Bond(date(2020,1,15), date(2030,1,15), 0.06, 2, "30/360")
    cb = compile_bond(b, date(2024,7,15)); r = 0.05
    curve = ZeroCurve([0.5, 1, 5, 10], [r]*4)
    expect = sum(cf*np.exp(-r*t) for cf, t in zip(cb.flows, cb.year_times))
    assert price_from_curve(cb, curve)[1] == pytest.approx(expect, rel=1e-12)

def test_curve_interpolation_and_extrapolation():
    c = ZeroCurve([1, 2], [0.02, 0.04])
    assert c.df(1) == pytest.approx(np.exp(-0.02)); assert c.df(2) == pytest.approx(np.exp(-0.08))
    assert c.df(0.5) == pytest.approx(np.exp(-0.01)); assert c.df(0) == 1.0
    assert 0 < c.df(1.5) < c.df(1)
    with pytest.raises(ValueError): ZeroCurve([2, 1], [0.1, 0.1])

def test_z_spread_roundtrip():
    b = Bond(date(2020,1,15), date(2030,1,15), 0.06, 2, "30/360")
    cb = compile_bond(b, date(2024,7,15)); curve = ZeroCurve([1,5,10],[0.03,0.04,0.05])
    clean = price_from_curve(cb, curve, 0.0123)[0]
    assert z_spread(cb, curve, clean) == pytest.approx(0.0123, abs=1e-9)

def test_elasticity_recovers_true_value():
    rng = np.random.default_rng(0); p = rng.uniform(95, 105, 400)
    q = 1e6 * (p/100) ** -1.8 * np.exp(rng.normal(0, 0.03, 400))
    r = fit_elasticity(p, q)
    assert r.e == pytest.approx(-1.8, abs=0.3) and r.ci95[0] < -1.8 < r.ci95[1] and r.elastic

def test_elasticity_guards():
    with pytest.raises(ValueError): fit_elasticity([100,100,100],[1,2,3])
    with pytest.raises(ValueError): fit_elasticity([100,101],[1,2])
    with pytest.raises(ValueError): fit_elasticity([100,101,102],[1,0,2])
    assert arc_elasticity(100, 10, 102, 9) == arc_elasticity(102, 9, 100, 10)

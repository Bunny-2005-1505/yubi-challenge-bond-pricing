import random
from datetime import date
from decimal import Decimal, getcontext
import pytest
from bondengine.bond import Bond
from bondengine.pricing import compile_bond, price_from_yield, yield_from_price, analytics

getcontext().prec = 50
B = Bond(date(2020,1,15), date(2030,1,15), 0.06, 2, "30/360")

def test_par_at_coupon_yield_on_coupon_date():
    cb = compile_bond(B, date(2024,7,15))
    clean, dirty = price_from_yield(cb, 0.06)
    assert clean == pytest.approx(100.0, abs=1e-9) and dirty == pytest.approx(100.0, abs=1e-9)

def test_accrued_midperiod_30_360():
    cb = compile_bond(B, date(2024,4,15))          # 90/180 of the period
    assert cb.accrued == pytest.approx(1.5)

def test_textbook_value():
    # 10y 6% semiannual priced at 5% on a coupon date, 20 periods remaining -> 107.7945811428
    b = Bond(date(2014,7,15), date(2024,7,15), 0.06, 2, "30/360")
    clean, _ = price_from_yield(compile_bond(b, date(2014,7,15)), 0.05)
    assert clean == pytest.approx(107.7945811428234, abs=1e-9)

def test_decimal_parity_random():
    rnd = random.Random(7)
    for _ in range(200):
        iss = date(2015, rnd.randint(1,12), rnd.randint(1,28))
        mat = date(rnd.randint(2026,2040), rnd.randint(1,12), rnd.randint(1,28))
        b = Bond(iss, mat, rnd.uniform(0,0.12), rnd.choice([1,2,4,12]), rnd.choice(["30/360","ACT/360","ACT/365F","ACT/ACT ISDA","30E/360","ACT/ACT ICMA"]))
        cb = compile_bond(b, date(2025, rnd.randint(1,12), rnd.randint(1,28)))
        y = rnd.uniform(-0.01, 0.2)
        got = price_from_yield(cb, y)[1]
        base = Decimal(1) + Decimal(y)/cb.freq
        ref = sum(Decimal(cf)*base**(-Decimal(t)) for cf,t in zip(cb.flows,cb.times))
        assert abs(Decimal(got) - ref) < Decimal("1e-9")

def test_price_decreasing_in_yield():
    cb = compile_bond(B, date(2024,3,3))
    ys = [i/1000 for i in range(-5, 300, 5)]
    ps = [price_from_yield(cb, y)[1] for y in ys]
    assert all(a > b for a, b in zip(ps, ps[1:]))

def test_convexity_positive_second_difference():
    cb = compile_bond(B, date(2024,3,3))
    h = 1e-4
    p = lambda y: price_from_yield(cb, y)[1]
    assert p(0.05-h) - 2*p(0.05) + p(0.05+h) > 0

def test_yield_roundtrip_random():
    rnd = random.Random(11)
    for _ in range(300):
        b = Bond(date(2018,1,1), date(rnd.randint(2026,2050),rnd.randint(1,12),rnd.randint(1,28)),
                 rnd.uniform(0,0.1), rnd.choice([1,2,4]), rnd.choice(["30/360","ACT/365F","ACT/ACT ICMA"]))
        cb = compile_bond(b, date(2025,rnd.randint(1,12),rnd.randint(1,28)))
        y = rnd.uniform(-0.02, 0.4)
        clean = price_from_yield(cb, y)[0]
        assert yield_from_price(cb, clean) == pytest.approx(y, abs=1e-9)

def test_analytics_vs_finite_difference():
    cb = compile_bond(B, date(2024,3,3)); y = 0.055; h = 1e-5
    a = analytics(cb, y)
    p = lambda yy: price_from_yield(cb, yy)[1]
    d_num = -(p(y+h) - p(y-h)) / (2*h) / p(y)
    c_num = (p(y+h) - 2*p(y) + p(y-h)) / h**2 / p(y)
    assert a.modified == pytest.approx(d_num, rel=1e-7)
    assert a.convexity == pytest.approx(c_num, rel=1e-5)
    assert a.dv01 == pytest.approx(a.modified * a.dirty * 1e-4)
    assert a.macaulay == pytest.approx(a.modified * (1 + y/2))
    assert a.yield_elasticity == pytest.approx(-a.modified * y)

def test_zero_coupon():
    b = Bond(date(2024,1,1), date(2029,1,1), 0.0, 0, "ACT/365F")
    cb = compile_bond(b, date(2024,1,1))
    clean, _ = price_from_yield(cb, 0.05)
    assert clean == pytest.approx(100 / 1.05 ** (1827/365), rel=1e-12)
    assert analytics(cb, 0.05).macaulay == pytest.approx(1827/365, rel=1e-12)

def test_edge_settlement():
    with pytest.raises(ValueError): compile_bond(B, date(2030,1,15))
    with pytest.raises(ValueError): compile_bond(B, date(2019,1,1))
    cb = compile_bond(B, date(2030,1,14))          # last day
    assert price_from_yield(cb, 0.06)[1] == pytest.approx(103/(1+0.03)**(1/180), rel=1e-12)

def test_bad_inputs():
    cb = compile_bond(B, date(2024,3,3))
    with pytest.raises(ValueError): price_from_yield(cb, -2.5)
    with pytest.raises(ValueError): yield_from_price(cb, -5)
    with pytest.raises(ValueError): yield_from_price(cb, 1e9)

def test_deterministic_bitwise():
    cb = compile_bond(B, date(2024,3,3))
    assert {price_from_yield(cb, 0.0731)[1] for _ in range(50)} == {price_from_yield(cb, 0.0731)[1]}

def test_extreme_yields_converge():
    cb = compile_bond(B, date(2024,3,3))
    for clean in (0.5, 10.0, 100.0, 250.0):
        y = yield_from_price(cb, clean)
        assert price_from_yield(cb, y)[0] == pytest.approx(clean, rel=1e-9)

from datetime import date
import pytest
from bondengine.daycount import year_fraction, days_30_360_us, days_30e_360

def test_known_values():
    assert year_fraction("ACT/360", date(2024,1,1), date(2024,7,1)) == 182/360
    assert year_fraction("ACT/365F", date(2024,1,1), date(2025,1,1)) == 366/365
    assert days_30_360_us(date(2024,1,31), date(2024,3,31)) == 60
    assert days_30e_360(date(2024,1,31), date(2024,3,31)) == 60
    # US rule: Feb-end to Feb-end
    assert days_30_360_us(date(2023,2,28), date(2024,2,29)) == 360

def test_isda_leap_split():
    # 2023-07-01 -> 2024-07-01 : 184/365 + 182/366
    got = year_fraction("ACT/ACT ISDA", date(2023,7,1), date(2024,7,1))
    assert got == pytest.approx(184/365 + 182/366, abs=1e-15)

def test_full_year_is_one():
    for conv in ("30/360","30E/360"):
        assert year_fraction(conv, date(2023,3,15), date(2024,3,15)) == pytest.approx(1.0, abs=1e-12)

def test_additivity_isda():
    a,b,c = date(2022,5,3), date(2023,9,9), date(2025,2,28)
    assert year_fraction("ACT/ACT ISDA",a,c) == pytest.approx(year_fraction("ACT/ACT ISDA",a,b)+year_fraction("ACT/ACT ISDA",b,c), abs=1e-12)

def test_unknown():
    with pytest.raises(ValueError):
        year_fraction("FOO", date(2024,1,1), date(2024,2,1))

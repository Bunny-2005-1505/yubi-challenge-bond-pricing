from datetime import date
import pytest
from bondengine.bond import Bond
from bondengine.calendar_utils import Calendar, add_months

def test_regular_semiannual():
    b = Bond(date(2020,1,15), date(2025,1,15), 0.06, 2, "30/360")
    p = b.schedule()
    assert len(p) == 10 and all(x.regular for x in p)
    assert p[0].start == date(2020,1,15) and p[-1].end == date(2025,1,15)
    assert all(x.coupon == pytest.approx(3.0) for x in p)

def test_contiguous_periods():
    b = Bond(date(2020,3,10), date(2026,1,31), 0.05, 4, "ACT/360")
    p = b.schedule()
    assert all(p[i].end == p[i+1].start for i in range(len(p)-1))
    assert p[-1].end == b.maturity

def test_short_first_stub():
    b = Bond(date(2020,2,20), date(2023,1,15), 0.06, 2, "30/360")
    p = b.schedule()
    assert not p[0].regular and p[0].coupon < 3.0

def test_eom_rolls():
    assert add_months(date(2024,2,29), 12, eom=True) == date(2025,2,28)
    assert add_months(date(2024,1,31), 1) == date(2024,2,29)
    b = Bond(date(2023,8,31), date(2025,2,28), 0.05, 2, "30/360", eom=True)
    ends = [x.end for x in b.schedule()]
    assert ends == [date(2024,2,29), date(2024,8,31), date(2025,2,28)]

def test_business_day_adjustment():
    cal = Calendar([date(2024,5,27)])            # Monday holiday
    assert cal.adjust(date(2024,5,25), "FOLLOWING") == date(2024,5,28)
    assert cal.adjust(date(2024,8,31), "MODIFIED_FOLLOWING") == date(2024,8,30)
    assert cal.adjust(date(2024,8,31), "PRECEDING") == date(2024,8,30)
    assert cal.add_business_days(date(2024,5,24), 1) == date(2024,5,28)

def test_zero_coupon_schedule():
    p = Bond(date(2024,1,1), date(2026,1,1), 0.0, 0).schedule()
    assert len(p) == 1 and p[0].coupon == 0.0

def test_validation():
    with pytest.raises(ValueError): Bond(date(2024,1,1), date(2023,1,1), 0.05)
    with pytest.raises(ValueError): Bond(date(2020,1,1), date(2024,1,1), 0.05, 3)
    with pytest.raises(ValueError): Bond(date(2020,1,1), date(2024,1,1), -0.01)
    with pytest.raises(ValueError): Bond(date(2020,1,1), date(2024,1,1), 0.05, 2, "BAD")

"""Term sheet + cash-flow schedule generation."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from typing import List, Optional

from .calendar_utils import Calendar, add_months
from .daycount import CONVENTIONS, year_fraction

VALID_FREQ = (0, 1, 2, 4, 12)   # 0 = zero-coupon
VALID_BDC = ("NONE", "FOLLOWING", "PRECEDING", "MODIFIED_FOLLOWING")


@dataclass(frozen=True)
class Period:
    start: date          # unadjusted accrual start
    end: date            # unadjusted accrual end (scheduled coupon date, used for yield math)
    pay_date: date       # business-day-adjusted payment date (cash settlement)
    coupon: float        # per 100 face
    regular: bool        # False for stub periods


@dataclass(frozen=True)
class Bond:
    """Term sheet. Face is normalised to 100; rate is annual (0.0725 = 7.25%)."""
    issue_date: date
    maturity: date
    coupon_rate: float
    frequency: int = 2
    day_count: str = "30/360"
    bdc: str = "FOLLOWING"
    eom: bool = False
    redemption: float = 100.0
    first_coupon: Optional[date] = None      # optional explicit first coupon (long/short first stub)

    def __post_init__(self):
        if self.frequency not in VALID_FREQ:
            raise ValueError(f"frequency must be one of {VALID_FREQ}")
        if self.day_count not in CONVENTIONS:
            raise ValueError(f"day_count must be one of {CONVENTIONS}")
        if self.bdc not in VALID_BDC:
            raise ValueError(f"bdc must be one of {VALID_BDC}")
        if self.maturity <= self.issue_date:
            raise ValueError("maturity must be after issue_date")
        if not (0.0 <= self.coupon_rate < 1.0):
            raise ValueError("coupon_rate must be in [0, 1)")
        if self.redemption <= 0:
            raise ValueError("redemption must be positive")

    # ---- schedule -------------------------------------------------------
    def schedule(self, cal: Calendar = Calendar()) -> List[Period]:
        """Backward generation from maturity (market standard). Dates strictly after
        issue_date become coupon dates; the leftover front period is a short stub."""
        if self.frequency == 0:
            return [Period(self.issue_date, self.maturity,
                           cal.adjust(self.maturity, self.bdc), 0.0, True)]
        step = 12 // self.frequency
        anchor = self.first_coupon or self.maturity
        ends: List[date] = []
        k = 0
        while True:
            d = add_months(anchor, -step * k, self.eom or _is_eom(anchor))
            if d <= self.issue_date:
                break
            ends.append(d)
            k += 1
        if self.first_coupon:   # extend forward from first coupon to maturity
            k = 1
            while True:
                d = add_months(self.first_coupon, step * k, self.eom)
                if d >= self.maturity:
                    break
                ends.append(d)
                k += 1
            ends.append(self.maturity)
        ends = sorted(set(ends))
        periods: List[Period] = []
        start = self.issue_date
        for i, end in enumerate(ends):
            regular_len = (end - add_months(end, -step, self.eom or _is_eom(end))).days
            frac_icma = (end - start).days / regular_len / self.frequency
            if self.day_count == "ACT/ACT ICMA":
                cpn = self.coupon_rate * frac_icma * 100.0
            else:
                cpn = self.coupon_rate * year_fraction(self.day_count, start, end) * 100.0
            regular = abs((end - start).days - regular_len) <= 3
            periods.append(Period(start, end, cal.adjust(end, self.bdc), cpn, regular))
            start = end
        return periods


def _is_eom(d: date) -> bool:
    import calendar
    return d.day == calendar.monthrange(d.year, d.month)[1] and d.day >= 28 and d.month != 2 or \
        (d.month == 2 and d.day == calendar.monthrange(d.year, 2)[1])

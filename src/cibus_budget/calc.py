"""Pure budget math. No I/O."""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta

DAY_IDX = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def parse_workdays(s: str) -> set[int]:
    try:
        return {DAY_IDX[p.strip().lower()[:3]] for p in s.split(",") if p.strip()}
    except KeyError as e:
        raise ValueError(f"bad weekday {e}; use e.g. sun,mon,tue,wed,thu") from None


def off_days(year: int, skip_holidays: bool = False, skip_purim: bool = False,
             skip_hanukkah: bool = False, extra: str = "") -> set[date]:
    """Dates that don't count as spending days (besides weekends)."""
    off: set[date] = set()
    if skip_holidays:
        import holidays

        off |= set(holidays.country_holidays("IL", years=year))
    if skip_purim or skip_hanukkah:
        from convertdate import hebrew

        if skip_purim:  # 14 Adar (Adar II in leap years)
            hy = year + 3760
            off.add(date(*hebrew.to_gregorian(hy, 13 if hebrew.leap(hy) else 12, 14)))
        if skip_hanukkah:  # 8 days from 25 Kislev; may start last year or end next year
            for hy in (year + 3760, year + 3761):
                start = date(*hebrew.to_gregorian(hy, 9, 25))
                off |= {start + timedelta(days=k) for k in range(8)}
    for part in extra.split(","):
        if part.strip():
            off.add(date.fromisoformat(part.strip()))
    return off


def working_days_left(today: date, workdays: set[int], include_today: bool = True,
                      off: set[date] | frozenset = frozenset()) -> int:
    last = calendar.monthrange(today.year, today.month)[1]
    d = today if include_today else today + timedelta(days=1)
    n = 0
    while d.month == today.month and d.day <= last:
        if d.weekday() in workdays and d not in off:
            n += 1
        d += timedelta(days=1)
    return n


def is_working_day(d: date, workdays: set[int], off: set[date] | frozenset = frozenset()) -> bool:
    return d.weekday() in workdays and d not in off


@dataclass
class Result:
    balance: float
    days_left: int
    max_per_day: float
    max_spendable: float
    leftover: float  # money unspent even at max/day
    needed_per_day: float
    level: str = "ok"  # ok | light | strong | danger

    @property
    def danger(self) -> bool:
        return self.level == "danger"

    def as_dict(self) -> dict:
        return {**self.__dict__, "danger": self.danger}

    def brief(self) -> str:
        if self.days_left == 0:
            return f"{self.balance:.0f} left, 0 days left. " + (
                "DANGER: WASTED." if self.balance > 0 else "ok.")
        base = f"{self.balance:.0f} left, {self.days_left}d. Need {self.needed_per_day:.0f}/d (max {self.max_per_day:.0f})."
        if self.level == "danger":
            lost = f" {self.leftover:.0f} will be lost." if self.leftover > 0 else ""
            return f"DANGER: {base}{lost} SPEND NOW!"
        if self.level == "strong":
            return f"STRONG WARNING: {base} Almost at your daily limit!"
        if self.level == "light":
            return f"LIGHT WARNING: {base} Soon you may lose money."
        return f"OK: {base}"


LEVELS = ["ok", "light", "strong", "danger"]


def compute(balance: float, days_left: int, max_per_day: float,
            light: float = 50, strong: float = 80) -> Result:
    """Level by needed NIS/day: >=light, >=strong, >=max_per_day (danger)."""
    max_spendable = days_left * max_per_day
    leftover = max(0.0, balance - max_spendable)
    need = balance / days_left if days_left else 0.0
    strong = min(strong, max_per_day)
    light = min(light, strong)
    if balance > 0 and (days_left == 0 or need >= max_per_day):
        level = "danger"
    elif need >= strong:
        level = "strong"
    elif need >= light:
        level = "light"
    else:
        level = "ok"
    return Result(balance, days_left, max_per_day, max_spendable, leftover, need, level)

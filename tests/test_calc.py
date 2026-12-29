from datetime import date

import pytest

from cibus_budget_pace import config
from cibus_budget_pace.calc import compute, off_days, parse_workdays, working_days_left

SUN_THU = parse_workdays("sun,mon,tue,wed,thu")


def test_full_month():
    # Dec 2026: 31 days, starts Tue. Sun-Thu count = 23
    assert working_days_left(date(2026, 12, 1), SUN_THU) == 23


def test_today_excluded():
    # 2026-12-28 is Monday; Mon..Thu 28-31 -> 4 incl today, 3 excl
    assert working_days_left(date(2026, 12, 28), SUN_THU) == 4
    assert working_days_left(date(2026, 12, 28), SUN_THU, include_today=False) == 3


def test_off_days():
    # Purim 2026 = Mar 3 (Tue); Hanukkah 2026 = Dec 5-12; Hanukkah 2025 started Dec 15
    assert date(2026, 3, 3) in off_days(2026, skip_purim=True)
    assert date(2026, 3, 3) not in off_days(2026)
    h = off_days(2026, skip_hanukkah=True)
    assert date(2026, 12, 5) in h and date(2026, 12, 12) in h and date(2026, 12, 13) not in h
    assert date(2026, 1, 1) not in h and date(2026, 12, 15) not in h
    assert date(2026, 4, 2) in off_days(2026, skip_holidays=True)  # Pesach
    assert date(2026, 12, 30) in off_days(2026, extra="2026-12-30, 2026-12-31")


def test_off_reduces_days():
    off = off_days(2026, skip_hanukkah=True)
    # Dec 2026: Hanukkah Dec 5(Sat) 6(Sun)-10(Thu) 11,12 -> 5 Sun-Thu days removed
    assert working_days_left(date(2026, 12, 1), SUN_THU, off=off) == 23 - 5


def test_critical_flags():
    assert compute(500, 4, 100).critical
    assert compute(500, 4, 100).leftover == 100
    assert not compute(399, 4, 100).critical


def test_levels():
    def lv(b):
        return compute(b, 4, 100).level  # need = b/4

    assert lv(100) == "info"        # 25/d
    assert lv(200) == "notice"     # 50/d
    assert lv(320) == "warning"    # 80/d
    assert lv(400) == "critical"    # 100/d
    assert lv(401) == "critical"
    assert compute(50, 0, 100).level == "critical"  # no days left, money left
    assert compute(0, 0, 100).level == "info"


def test_config_roundtrip(tmp_path, monkeypatch):
    from cibus_budget_pace import config

    monkeypatch.setattr(config, "HOME", tmp_path)
    monkeypatch.setattr(config, "FILE", tmp_path / "config.toml")
    config.update(user="a@b.c", time="08:45", skip_holidays=True, max_per_day=120)
    cfg = config.load()
    assert cfg == {"user": "a@b.c", "time": "08:45", "skip_holidays": True, "max_per_day": 120}
    assert config.coerce("skip_holidays", "yes") is True
    assert config.coerce("max_per_day", "90") == 90


def test_notify_threshold_always():
    assert config.coerce("notify_threshold", "always") == 0
    assert config.coerce("notify_threshold", "80") == 80


@pytest.mark.parametrize("key,raw,want", [
    ("time", "8:5", "08:05"), ("workdays", "Sun,Mon", "sun,mon"), ("via", "TEAMS", "teams"),
    ("notify_style", "popup", "popup"), ("max_per_day", "120", 120), ("skip_holidays", "off", False),
    ("off_dates", "2026-12-30, 2027-01-05", "2026-12-30, 2027-01-05"),
])
def test_coerce_ok(key, raw, want):
    assert config.coerce(key, raw) == want


@pytest.mark.parametrize("key,raw", [
    ("time", "25:99"), ("time", "abc"), ("workdays", "funday"), ("via", "slack"),
    ("notify_style", "loud"), ("max_per_day", "lots"), ("max_per_day", "-5"),
    ("skip_holidays", "maybe"), ("off_dates", "tomorrow"), ("nope", "1"),
])
def test_coerce_bad(key, raw):
    with pytest.raises(ValueError):
        config.coerce(key, raw)


def test_build_plist():
    from pathlib import Path

    from cibus_budget_pace import schedule

    p = schedule.build_plist({"time": "08:45", "workdays": "sun,thu"}, "/x/cibus-budget-pace", Path("/h"))
    assert p["ProgramArguments"] == ["/x/cibus-budget-pace", "check", "--notify"]
    assert p["StartCalendarInterval"] == [{"Weekday": 4, "Hour": 8, "Minute": 45},   # thu (launchd: 0 = Sunday)
                                          {"Weekday": 0, "Hour": 8, "Minute": 45}]
    assert p["StandardOutPath"] == "/h/run.log"


def test_build_units():
    from pathlib import Path

    from cibus_budget_pace import schedule

    service, timer = schedule.build_units({"time": "08:45", "workdays": "sun,thu"}, "/x/cibus-budget-pace", Path("/h"))
    assert "ExecStart=/x/cibus-budget-pace check --notify" in service
    assert "StandardOutput=append:/h/run.log" in service
    assert "OnCalendar=Thu,Sun *-*-* 08:45:00" in timer


def test_custom_cutoffs():
    assert compute(180, 4, 100, notice=30, warning=45).level == "warning"   # 45/d
    assert compute(120, 4, 100, notice=30, warning=45).level == "notice"    # 30/d
    assert compute(119, 4, 100, notice=30, warning=45).level == "info"


def test_critical_cutoff_below_max():
    assert compute(280, 4, 100, critical=70).level == "critical"   # 70/d
    assert compute(276, 4, 100, critical=70).level == "notice"     # 69/d, below critical 70
    assert compute(280, 4, 100, critical=70).leftover == 0


def test_critical_cutoff_above_max_is_capped():
    assert compute(400, 4, 100, critical=500).level == "critical"


def test_build_schtasks():
    from pathlib import Path

    from cibus_budget_pace import schedule

    a = schedule.build_schtasks({"time": "8:05", "workdays": "sun,thu"}, Path("C:/h/run.cmd"))
    assert a[a.index("/D") + 1] == "THU,SUN"
    assert a[a.index("/ST") + 1] == "08:05"
    assert a[a.index("/SC") + 1] == "WEEKLY"

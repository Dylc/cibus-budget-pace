from datetime import date

from cibus_budget.calc import compute, off_days, parse_workdays, working_days_left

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


def test_danger_flags():
    assert compute(500, 4, 100).danger
    assert compute(500, 4, 100).leftover == 100
    assert not compute(399, 4, 100).danger


def test_levels():
    lv = lambda b: compute(b, 4, 100).level  # need = b/4
    assert lv(100) == "ok"        # 25/d
    assert lv(200) == "light"     # 50/d
    assert lv(320) == "strong"    # 80/d
    assert lv(400) == "danger"    # 100/d
    assert lv(401) == "danger"
    assert compute(50, 0, 100).level == "danger"  # no days left, money left
    assert compute(0, 0, 100).level == "ok"


def test_config_roundtrip(tmp_path, monkeypatch):
    from cibus_budget import config

    monkeypatch.setattr(config, "HOME", tmp_path)
    monkeypatch.setattr(config, "FILE", tmp_path / "config.toml")
    config.update(user="a@b.c", time="08:45", skip_holidays=True, max_per_day=120)
    cfg = config.load()
    assert cfg == {"user": "a@b.c", "time": "08:45", "skip_holidays": True, "max_per_day": 120}
    assert config.coerce("skip_holidays", "yes") is True
    assert config.coerce("max_per_day", "90") == 90

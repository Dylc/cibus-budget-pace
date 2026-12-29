import json
from datetime import date

import pytest
from typer.testing import CliRunner

from cibus_budget import cli

runner = CliRunner()


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch, tmp_path):
    """Pin 'today' to Sun 2026-11-01 (22 days left with the default Sun-Thu, no holidays)."""
    class D(date):
        @classmethod
        def today(cls):
            return cls(2026, 11, 1)

    monkeypatch.setattr(cli, "date", D)
    monkeypatch.setattr("cibus_budget.config.HOME", tmp_path)
    monkeypatch.setattr("cibus_budget.config.FILE", tmp_path / "config.toml")
    for k in list(__import__("os").environ):
        if k.startswith("CIBUS_"):
            monkeypatch.delenv(k)


def run(*args):
    return runner.invoke(cli.app, ["check", "--no-skip-purim", "--no-skip-hanukkah", *args])


def test_json_ok():
    r = run("--balance", "60", "--json", "--workdays", "sun", "--exclude-today")
    assert r.exit_code == 0
    d = json.loads(r.stdout)
    assert d["level"] == "ok" and d["danger"] is False and d["days_left"] == 4
    assert d["needed_per_day"] == 15


def test_danger_exit_code_1():
    r = run("--balance", "600", "--json", "--workdays", "sun", "--exclude-today")
    assert r.exit_code == 1
    d = json.loads(r.stdout)
    assert d["danger"] is True and d["leftover"] == 200


def test_text_output():
    r = run("--balance", "60", "--workdays", "sun", "--exclude-today")
    assert r.stdout.strip() == "OK: 60 left, 4d. Need 15/d (max 100)."


def test_off_dates_reduce_days():
    r = run("--balance", "60", "--json", "--workdays", "sun", "--exclude-today",
            "--off-dates", "2026-11-15")
    assert json.loads(r.stdout)["days_left"] == 3


def test_simulate_bad_level():
    r = run("--simulate", "nope")
    assert r.exit_code == 2


def test_notify_silent_on_non_working_day():
    # 2026-11-01 is a Sunday; workdays=mon makes it a non-working day
    r = run("--balance", "600", "--workdays", "mon", "--notify")
    assert r.exit_code == 0 and r.stdout == ""


def test_notify_unknown_via():
    r = run("--balance", "60", "--workdays", "sun", "--notify", "--notify-threshold", "0", "--via", "slack")
    assert r.exit_code == 2


def test_notify_mac_called(monkeypatch):
    calls = []
    monkeypatch.setattr(cli.notifier, "notify_mac", lambda res: calls.append(("banner", res.level)))
    monkeypatch.setattr(cli.notifier, "notify_popup", lambda res: calls.append(("popup", res.level)))
    run("--balance", "60", "--workdays", "sun", "--notify", "--notify-threshold", "0")
    run("--balance", "600", "--workdays", "sun", "--notify")
    assert calls == [("banner", "ok"), ("popup", "danger")]


def test_notify_below_threshold_is_silent(monkeypatch):
    calls = []
    monkeypatch.setattr(cli.notifier, "notify_mac", lambda res: calls.append(1))
    run("--balance", "60", "--workdays", "sun", "--notify")  # need 15 < 50
    assert calls == []

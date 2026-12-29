import json
from datetime import date

import pytest
from typer.testing import CliRunner

from cibus_budget_pace import cli

runner = CliRunner()


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch, tmp_path):
    """Pin 'today' to Sun 2026-11-01 (22 days left with the default Sun-Thu, no holidays)."""
    class D(date):
        @classmethod
        def today(cls):
            return cls(2026, 11, 1)

    monkeypatch.setattr(cli, "date", D)
    monkeypatch.setattr("cibus_budget_pace.config.HOME", tmp_path)
    monkeypatch.setattr("cibus_budget_pace.config.FILE", tmp_path / "config.toml")
    for k in list(__import__("os").environ):
        if k.startswith("CIBUS_"):
            monkeypatch.delenv(k)


def run(*args):
    return runner.invoke(cli.app, ["check", "--no-skip-purim", "--no-skip-hanukkah", *args])


def test_json_ok():
    r = run("--balance", "60", "--json", "--workdays", "sun", "--exclude-today")
    assert r.exit_code == 0
    d = json.loads(r.stdout)
    assert d["level"] == "info" and d["critical"] is False and d["days_left"] == 4
    assert d["needed_per_day"] == 15


def test_critical_exit_code_1():
    r = run("--balance", "600", "--json", "--workdays", "sun", "--exclude-today")
    assert r.exit_code == 1
    d = json.loads(r.stdout)
    assert d["critical"] is True and d["leftover"] == 200


def test_text_output():
    r = run("--balance", "60", "--workdays", "sun", "--exclude-today")
    assert r.stdout.strip() == "INFO: 60 left, 4d. Need 15/d (max 100)."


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
    assert calls == [("banner", "info"), ("popup", "critical")]


def test_notify_below_threshold_is_silent(monkeypatch):
    calls = []
    monkeypatch.setattr(cli.notifier, "notify_mac", lambda res: calls.append(1))
    run("--balance", "60", "--workdays", "sun", "--notify")  # need 15 < 50
    assert calls == []


def _failing_fetch(monkeypatch, exc):
    def boom(debug=False, retry=False):
        raise exc

    monkeypatch.setattr(cli.fetch, "fetch_balance", boom)


def test_notify_on_login_needed(monkeypatch):
    sent = []
    _failing_fetch(monkeypatch, cli.fetch.FetchError("x", "login"))
    monkeypatch.setattr(cli.notifier, "notify_failure", lambda text, sticky=True: sent.append((text, sticky)))
    r = run("--workdays", "sun", "--notify")
    assert r.exit_code != 0
    assert sent == [("Cibus login needed. Run: cibus-budget-pace login", True)]


def test_notify_on_other_failure_native_style(monkeypatch):
    sent = []
    _failing_fetch(monkeypatch, cli.fetch.FetchError("Cibus API error: HTTP 500. Try again later."))
    monkeypatch.setattr(cli.notifier, "notify_failure", lambda text, sticky=True: sent.append((text, sticky)))
    run("--workdays", "sun", "--notify", "--style", "native")
    assert sent == [("Could not read your Cibus balance. Cibus API error: HTTP 500. Try again later.", False)]


def test_notify_on_unexpected_exception(monkeypatch):
    sent = []
    _failing_fetch(monkeypatch, OSError("no route"))
    monkeypatch.setattr(cli.notifier, "notify_failure", lambda text, sticky=True: sent.append(text))
    r = run("--workdays", "sun", "--notify")
    assert r.exit_code != 0 and "OSError: no route" in sent[0]


def test_failure_without_notify_flag_is_not_notified(monkeypatch):
    sent = []
    _failing_fetch(monkeypatch, cli.fetch.FetchError("x", "login"))
    monkeypatch.setattr(cli.notifier, "notify_failure", lambda *a, **k: sent.append(1))
    run("--workdays", "sun")
    assert sent == []


def test_failure_silent_on_non_working_day(monkeypatch):
    sent = []
    _failing_fetch(monkeypatch, cli.fetch.FetchError("x", "login"))
    monkeypatch.setattr(cli.notifier, "notify_failure", lambda *a, **k: sent.append(1))
    r = run("--workdays", "mon", "--notify")
    assert r.exit_code == 0 and sent == []


def test_failure_notification_error_does_not_mask(monkeypatch):
    _failing_fetch(monkeypatch, cli.fetch.FetchError("x", "login"))

    def bad(*a, **k):
        raise RuntimeError("osascript died")

    monkeypatch.setattr(cli.notifier, "notify_failure", bad)
    r = run("--workdays", "sun", "--notify")
    assert r.exit_code != 0
    assert "could not send failure notification" in r.output


def test_failure_teams(monkeypatch):
    sent = []
    _failing_fetch(monkeypatch, cli.fetch.FetchError("x", "login"))
    monkeypatch.setenv("CIBUS_TEAMS_WEBHOOK", "https://hook")
    monkeypatch.setattr(cli.notifier, "send_teams", lambda hook, text: sent.append((hook, text)))
    run("--workdays", "sun", "--notify", "--via", "teams")
    assert sent == [("https://hook", "Cibus login needed. Run: cibus-budget-pace login")]


def test_notify_run_retries_network(monkeypatch):
    seen = []
    monkeypatch.setattr(cli.fetch, "fetch_balance", lambda debug=False, retry=False: seen.append(retry) or 60.0)
    run("--workdays", "sun")
    run("--workdays", "sun", "--notify")
    assert seen == [False, True]


def test_simulate_accepts_old_names():
    r = run("--simulate", "danger", "--json", "--workdays", "sun,mon,tue,wed,thu,fri,sat")
    assert r.exit_code == 1 and json.loads(r.stdout)["level"] == "critical"


def test_old_option_names_still_work():
    r = run("--balance", "60", "--json", "--workdays", "sun", "--exclude-today", "--light", "10")
    assert json.loads(r.stdout)["level"] == "notice"  # 15/d >= 10


def test_critical_option():
    r = run("--balance", "60", "--json", "--workdays", "sun", "--exclude-today", "--critical", "15")
    assert r.exit_code == 1 and json.loads(r.stdout)["level"] == "critical"

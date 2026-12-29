from cibus_budget_pace.calc import compute
from cibus_budget_pace.notify import format_result


def fmt(balance, days, level_max=100):
    return format_result(compute(balance, days, level_max))


def test_ok():
    title, sub, body = fmt(60, 3)
    assert title == "🟢 Cibus · All good"
    assert sub == "₪60 left · 3 working days"
    assert body == "You're on track: about ₪20/day (max ₪100)."


def test_light_strong():
    assert fmt(180, 3)[0].startswith("🟡")
    assert "Spend about ₪60/day" in fmt(180, 3)[2]
    assert fmt(270, 3)[0].startswith("🟠")
    assert "Almost no slack" in fmt(270, 3)[2]


def test_danger_with_loss():
    title, _, body = fmt(500, 4)
    assert title.startswith("🔴")
    assert "₪100 will be lost" in body


def test_danger_exact_max_no_loss():
    assert "Spend it all" in fmt(400, 4)[2]


def test_singular_day():
    assert fmt(50, 1)[1] == "₪50 left · 1 working day"


def test_no_days_left():
    _, _, body = fmt(70, 0)
    assert body == "No working days left this month. ₪70 will be lost."
    assert fmt(0, 0)[2] == "No working days left this month."


def test_linux_notify_send(monkeypatch):
    import subprocess

    from cibus_budget_pace import config, notify

    monkeypatch.setattr(config, "IS_MAC", False)
    monkeypatch.setattr(notify.shutil, "which", lambda n: f"/usr/bin/{n}" if n == "notify-send" else None)
    seen = {}
    monkeypatch.setattr(subprocess, "run", lambda argv, **k: seen.setdefault("argv", argv))
    notify.mac_notify("body", "title", "Basso", "sub")
    assert seen["argv"][0] == "notify-send" and "critical" in seen["argv"]
    assert seen["argv"][-2:] == ["title", "sub\nbody"]

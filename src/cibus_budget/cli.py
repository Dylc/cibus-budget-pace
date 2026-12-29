from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Optional

import typer

from . import config
from .calc import LEVELS, compute, is_working_day, off_days, parse_workdays, working_days_left

app = typer.Typer(add_completion=False, help="Cibus budget vs working days left.")
config_app = typer.Typer(help="Show or change settings.")
app.add_typer(config_app, name="config")

PLIST = Path.home() / "Library" / "LaunchAgents" / "com.cibus-budget.daily.plist"
LABEL = "com.cibus-budget.daily"
CHROME = Path("/Applications/Google Chrome.app")


@app.callback()
def _main():
    config.bootstrap()  # env > .env > config.toml; runs before options are parsed


def _exe() -> str:
    return str(Path(sys.executable).parent / "cibus-budget")


# ------------------------------------------------------------------ login / check
@app.command()
def login():
    """One-time visible login (handles 2FA), saves session."""
    from .fetch import login as _login

    _login()


@app.command()
def check(
    max_per_day: float = typer.Option(config.DEFAULTS["max_per_day"], envvar="CIBUS_MAX_PER_DAY"),
    workdays: str = typer.Option(config.DEFAULTS["workdays"], envvar="CIBUS_WORKDAYS"),
    skip_holidays: bool = typer.Option(config.DEFAULTS["skip_holidays"], "--skip-holidays", envvar="CIBUS_SKIP_HOLIDAYS",
                                       help="Skip official Israeli holidays"),
    skip_purim: bool = typer.Option(config.DEFAULTS["skip_purim"], "--skip-purim/--no-skip-purim", envvar="CIBUS_SKIP_PURIM"),
    skip_hanukkah: bool = typer.Option(config.DEFAULTS["skip_hanukkah"], "--skip-hanukkah/--no-skip-hanukkah",
                                       envvar="CIBUS_SKIP_HANUKKAH", help="Skip the 8 days of Hanukkah"),
    off_dates: str = typer.Option(config.DEFAULTS["off_dates"], envvar="CIBUS_OFF_DATES", help="Extra days off: YYYY-MM-DD,YYYY-MM-DD"),
    include_today: bool = typer.Option(True, "--include-today/--exclude-today"),
    balance: Optional[float] = typer.Option(None, help="Skip fetch, use this balance (testing)"),
    as_json: bool = typer.Option(False, "--json"),
    debug: bool = typer.Option(False, help="Print raw budget fields"),
    notify: bool = typer.Option(False, "--notify", help="Send result as notification"),
    via: str = typer.Option(config.DEFAULTS["via"], "--via", envvar="CIBUS_NOTIFY_VIA", help="mac | teams"),
    notify_threshold: float = typer.Option(config.DEFAULTS["notify_threshold"], "--notify-threshold", envvar="CIBUS_NOTIFY_THRESHOLD",
                                           help="With --notify: notify only if you need >= this NIS/day (0 = always)"),
    style: str = typer.Option(config.DEFAULTS["notify_style"], "--style", envvar="CIBUS_NOTIFY_STYLE",
                              help="hybrid (banner for ok/light, sticky popup for strong/danger) | native | popup"),
    light: float = typer.Option(config.DEFAULTS["light"], envvar="CIBUS_LIGHT", help="Light warning when need/day >= this"),
    strong: float = typer.Option(config.DEFAULTS["strong"], envvar="CIBUS_STRONG", help="Strong warning when need/day >= this"),
    simulate: Optional[str] = typer.Option(None, help="Test: fake balance for level ok|light|strong|danger"),
    force: bool = typer.Option(False, "--force", help="With --notify: also on a non-working day"),
):
    """Print short status. Exit 1 if danger."""
    wd = parse_workdays(workdays)
    off = off_days(date.today().year, skip_holidays, skip_purim, skip_hanukkah, off_dates)
    if simulate and balance is None:
        if simulate not in LEVELS:
            typer.echo("--simulate must be ok|light|strong|danger", err=True)
            raise typer.Exit(2)
        need = {"ok": 0.3, "light": 0.6, "strong": 0.9, "danger": 1.5}[simulate] * max_per_day
        balance = round(need * max(1, working_days_left(date.today(), wd, include_today, off)))
    if notify and not simulate and not force and not is_working_day(date.today(), wd, off):
        raise typer.Exit(0)  # scheduled run on a non-working day: stay silent
    if balance is None:
        from .fetch import fetch_balance

        balance = fetch_balance(debug)
    days = working_days_left(date.today(), wd, include_today, off)
    r = compute(balance, days, max_per_day, light, strong)
    msg = r.brief()
    typer.echo(json.dumps(r.as_dict()) if as_json else msg)
    if notify and (r.level == "danger" or r.needed_per_day >= notify_threshold):
        from . import notify as n

        if via == "mac":
            sticky = style == "popup" or (style == "hybrid" and r.level in ("strong", "danger"))
            n.notify_popup(r) if sticky else n.notify_mac(r)
        elif via == "teams":
            hook = os.getenv("CIBUS_TEAMS_WEBHOOK")
            if not hook:
                typer.echo("CIBUS_TEAMS_WEBHOOK not set", err=True)
                raise typer.Exit(2)
            n.send_teams(hook, msg)
        else:
            typer.echo(f"unknown --via {via}; use mac|teams", err=True)
            raise typer.Exit(2)
    raise typer.Exit(1 if r.danger else 0)


# ------------------------------------------------------------------ schedule
def _install_schedule() -> str:
    """(Re)install the launchd job from config.toml. Returns a one-line summary."""
    import plistlib

    cfg = {**config.DEFAULTS, **config.load()}
    hh, mm = (int(x) for x in str(cfg["time"]).split(":"))
    log = config.HOME / "run.log"
    plist = {
        "Label": LABEL,
        "ProgramArguments": [_exe(), "check", "--notify"],  # all settings come from config.toml
        "WorkingDirectory": str(config.HOME),
        "StartCalendarInterval": [
            {"Weekday": (d + 1) % 7, "Hour": hh, "Minute": mm}
            for d in sorted(parse_workdays(cfg["workdays"]))
        ],
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
    }
    config.HOME.mkdir(parents=True, exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    with PLIST.open("wb") as f:
        plistlib.dump(plist, f)
    gui = f"gui/{os.getuid()}"
    try:
        subprocess.run(["launchctl", "bootout", gui, str(PLIST)], capture_output=True)
        r = subprocess.run(["launchctl", "bootstrap", gui, str(PLIST)], capture_output=True, text=True)
    except FileNotFoundError:
        typer.echo("launchctl not found. The daily job needs macOS.", err=True)
        raise typer.Exit(1)
    if r.returncode != 0:
        typer.echo(f"launchctl bootstrap failed: {(r.stderr or r.stdout).strip()[:200]}", err=True)
        raise typer.Exit(1)
    return f"daily {cfg['time']} on {cfg['workdays']}. log: {log}"


@app.command("schedule-install")
def schedule_install(
    time: Optional[str] = typer.Option(None, help="HH:MM local time"),
    workdays: Optional[str] = typer.Option(None),
    skip_holidays: Optional[bool] = typer.Option(None, "--skip-holidays/--no-skip-holidays"),
    notify_threshold: Optional[str] = typer.Option(None, "--notify-threshold",
                                                   help="NIS/day you must need before notifying, or 'always'"),
    via: Optional[str] = typer.Option(None, "--via"),
    run_now: bool = typer.Option(True, "--run-now/--no-run-now", help="Fetch the balance right after installing"),
):
    """Install/update the daily macOS job. Given options are saved to config.toml."""
    try:
        time = config.coerce("time", time) if time else None
        workdays = config.coerce("workdays", workdays) if workdays else None
        via = config.coerce("via", via) if via else None
        thr = config.coerce("notify_threshold", notify_threshold) if notify_threshold is not None else None
    except ValueError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2)
    config.update(time=time, workdays=workdays, skip_holidays=skip_holidays,
                  notify_threshold=thr, via=via)
    typer.echo("installed: " + _install_schedule())
    if run_now:
        typer.echo("your current state:")
        subprocess.run([_exe(), "check", "--notify", "--notify-threshold", "0", "--force"])


@app.command("schedule-remove")
def schedule_remove():
    """Remove the daily job."""
    try:
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(PLIST)], capture_output=True)
    except FileNotFoundError:
        pass  # not macOS: nothing was loaded
    PLIST.unlink(missing_ok=True)
    typer.echo("removed")


# ------------------------------------------------------------------ setup / config / password
@app.command()
def setup(
    skip_login: bool = typer.Option(False, help="Don't open the browser login"),
    skip_schedule: bool = typer.Option(False, help="Don't install the daily job"),
):
    """Guided first-time setup (safe to re-run)."""
    cfg = {**config.DEFAULTS, **config.load()}
    if not CHROME.exists():
        typer.echo("Google Chrome not found. Install it first: https://www.google.com/chrome/")
        raise typer.Exit(1)

    typer.echo("== Cibus budget setup ==")
    user = typer.prompt("Cibus username (email / phone)", default=cfg.get("user") or None)
    pw = typer.prompt("Cibus password (hidden; Enter = keep current)", hide_input=True,
                      default="", show_default=False)
    if pw:
        config.keychain_set(user, pw)
    elif not config.keychain_get(user):
        typer.echo("No password stored for this user. Run: cibus-budget password")
        raise typer.Exit(1)
    cfg.update(
        user=user,
        time=typer.prompt("Daily reminder time (HH:MM)", default=cfg["time"]),
        max_per_day=int(typer.prompt("Max you spend per day (NIS)", default=cfg["max_per_day"])),
        workdays=typer.prompt("Working days", default=cfg["workdays"]),
        skip_holidays=typer.confirm("Skip official Israeli holidays?", default=cfg["skip_holidays"]),
    )
    always = typer.confirm("Notify every working day, even when all is fine?",
                           default=cfg["notify_threshold"] == 0)
    thr = 0 if always else float(typer.prompt(
        "Notify only when you must spend at least this many NIS per day (50 = light warning)",
        default=cfg["notify_threshold"] or 50))
    cfg["notify_threshold"] = int(thr) if float(thr).is_integer() else thr
    both = typer.confirm("Skip Purim and Hanukkah days?", default=cfg["skip_purim"] and cfg["skip_hanukkah"])
    cfg.update(skip_purim=both, skip_hanukkah=both)
    h, m = str(cfg["time"]).split(":")
    cfg["time"] = f"{int(h):02d}:{int(m):02d}"
    parse_workdays(cfg["workdays"])  # validate
    config.save(cfg)
    config.bootstrap()
    typer.echo(f"\nSaved settings: {config.FILE}\nPassword: macOS Keychain (item '{config.SERVICE}')")

    if not skip_login:
        typer.echo("\nChrome will open. Log in and enter the OTP code there.")
        from .fetch import login as _login

        _login()
    if not skip_schedule:
        typer.echo("\ninstalled: " + _install_schedule())
    typer.echo("\nYour current state:")
    subprocess.run([_exe(), "check"] + ([] if skip_schedule else ["--notify", "--notify-threshold", "0", "--force"]))
    typer.echo("\nDone. Change anything later: cibus-budget config show")


@app.command()
def password():
    """Change the stored Cibus password (Keychain)."""
    user = config.load().get("user")
    if not user:
        typer.echo("No user yet. Run: cibus-budget setup")
        raise typer.Exit(1)
    config.keychain_set(user, typer.prompt(f"New password for {user}", hide_input=True))
    typer.echo("saved to Keychain")


@config_app.command("show")
def config_show():
    """Show settings and where everything is stored."""
    cfg = {**config.DEFAULTS, **config.load()}
    user = cfg.get("user", "(not set)")
    has_pw = bool(cfg.get("user")) and config.keychain_get(cfg["user"]) is not None
    typer.echo(f"settings file : {config.FILE}")
    typer.echo(f"username      : {user}   (change: cibus-budget config set user NAME)")
    typer.echo(f"password      : {'stored' if has_pw else 'NOT stored'} in macOS Keychain, item "
               f"'{config.SERVICE}'   (change: cibus-budget password)")
    typer.echo(f"session       : {config.HOME / 'token'}  (renew: cibus-budget login)")
    typer.echo(f"daily job     : {'installed' if PLIST.exists() else 'not installed'}  log: {config.HOME / 'run.log'}")
    typer.echo("settings:")
    for k in config.DEFAULTS:
        typer.echo(f"  {k:13} = {cfg[k]}")
    typer.echo("change one: cibus-budget config set KEY VALUE   (e.g. config set time 08:45)")


@config_app.command("set")
def config_set(key: str, value: str):
    """Change a setting. Changing time/workdays also updates the daily job."""
    try:
        v = config.coerce(key, value)
    except ValueError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2)
    config.update(**{key: v})
    typer.echo(f"{key} = {v}")
    if key in ("time", "workdays") and PLIST.exists():
        typer.echo("daily job updated: " + _install_schedule())


@app.command()
def uninstall(purge: bool = typer.Option(False, help="Also delete settings, session and Keychain password")):
    """Remove the daily job (and with --purge, all saved data)."""
    schedule_remove()
    if purge:
        import shutil

        user = config.load().get("user")
        if user:
            config.keychain_delete(user)
        shutil.rmtree(config.HOME, ignore_errors=True)
        typer.echo(f"deleted {config.HOME} and Keychain item")
    typer.echo("to remove the program: uv tool uninstall cibus-budget")

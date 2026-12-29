from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import date
from pathlib import Path

import typer

from . import config, fetch, schedule
from . import notify as notifier
from .calc import LEGACY_LEVELS, LEVELS, compute, is_working_day, off_days, parse_workdays, working_days_left

app = typer.Typer(add_completion=False, help="Cibus budget vs working days left.")
config_app = typer.Typer(help="Show or change settings.")
app.add_typer(config_app, name="config")

CHROME = (Path("/Applications/Google Chrome.app") if config.IS_MAC
          else Path(os.getenv("PROGRAMFILES", r"C:\Program Files")) / "Google/Chrome/Application/chrome.exe" if config.IS_WIN
          else Path("/opt/google/chrome/chrome"))
STORE = "macOS Keychain" if config.IS_MAC else "Windows Credential Manager" if config.IS_WIN else "system keyring (secret-tool)"


@app.callback()
def _main():
    config.bootstrap()  # env > .env > config.toml; runs before options are parsed


# ------------------------------------------------------------------ login / check
@app.command()
def login():
    """One-time visible login (handles 2FA), saves session."""
    fetch.login()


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
    balance: float | None = typer.Option(None, help="Skip fetch, use this balance (testing)"),
    as_json: bool = typer.Option(False, "--json"),
    debug: bool = typer.Option(False, help="Print raw budget fields"),
    notify: bool = typer.Option(False, "--notify", help="Send result as notification"),
    via: str = typer.Option(config.DEFAULTS["via"], "--via", envvar="CIBUS_NOTIFY_VIA", help="mac | teams"),
    notify_threshold: float = typer.Option(config.DEFAULTS["notify_threshold"], "--notify-threshold", envvar="CIBUS_NOTIFY_THRESHOLD",
                                           help="With --notify: notify only if you need >= this NIS/day (0 = always)"),
    style: str = typer.Option(config.DEFAULTS["notify_style"], "--style", envvar="CIBUS_NOTIFY_STYLE",
                              help="hybrid (banner for info/notice, sticky popup for warning/critical) | native | popup"),
    notice: float = typer.Option(config.DEFAULTS["notice"], "--notice", "--light", envvar=["CIBUS_NOTICE", "CIBUS_LIGHT"],
                                 help="Notice when need/day >= this"),
    warning: float = typer.Option(config.DEFAULTS["warning"], "--warning", "--strong", envvar=["CIBUS_WARNING", "CIBUS_STRONG"],
                                  help="Warning when need/day >= this"),
    critical: float = typer.Option(config.DEFAULTS["critical"], "--critical", envvar="CIBUS_CRITICAL",
                                   help="Critical when need/day >= this (0 = your max per day)"),
    simulate: str | None = typer.Option(None, help="Test: fake balance for level info|notice|warning|critical"),
    force: bool = typer.Option(False, "--force", help="With --notify: also on a non-working day"),
):
    """Print short status. Exit 1 if critical."""
    wd = parse_workdays(workdays)
    off = off_days(date.today().year, skip_holidays, skip_purim, skip_hanukkah, off_dates)
    if simulate and balance is None:
        simulate = LEGACY_LEVELS.get(simulate, simulate)
        if simulate not in LEVELS:
            typer.echo("--simulate must be info|notice|warning|critical", err=True)
            raise typer.Exit(2)
        need = {"info": 0.3, "notice": 0.6, "warning": 0.9, "critical": 1.5}[simulate] * max_per_day
        balance = round(need * max(1, working_days_left(date.today(), wd, include_today, off)))
    if notify and not simulate and not force and not is_working_day(date.today(), wd, off):
        raise typer.Exit(0)  # scheduled run on a non-working day: stay silent
    if balance is None:
        try:
            balance = fetch.fetch_balance(debug, retry=notify)  # unattended run: retry flaky network
        except (SystemExit, Exception) as e:
            if notify:
                _notify_failure(e, via, style)
            raise
    days = working_days_left(date.today(), wd, include_today, off)
    r = compute(balance, days, max_per_day, notice, warning, critical)
    msg = r.brief()
    typer.echo(json.dumps(r.as_dict()) if as_json else msg)
    if notify and (r.level == "critical" or r.needed_per_day >= notify_threshold):
        if via == "mac":
            sticky = style == "popup" or (style == "hybrid" and r.level in ("warning", "critical"))
            notifier.notify_popup(r) if sticky else notifier.notify_mac(r)
        elif via == "teams":
            hook = os.getenv("CIBUS_TEAMS_WEBHOOK")
            if not hook:
                typer.echo("CIBUS_TEAMS_WEBHOOK not set", err=True)
                raise typer.Exit(2)
            notifier.send_teams(hook, msg)
        else:
            typer.echo(f"unknown --via {via}; use mac|teams", err=True)
            raise typer.Exit(2)
    raise typer.Exit(1 if r.critical else 0)


def _failure_text(e: BaseException) -> str:
    if isinstance(e, fetch.FetchError) and e.kind == "login":
        return "Cibus login needed. Run: cibus-budget-pace login"
    why = str(e) if isinstance(e, SystemExit) else f"{type(e).__name__}: {e}"
    return f"Could not read your Cibus balance. {why}"[:300]


def _notify_failure(e: BaseException, via: str, style: str) -> None:
    """Tell the user a scheduled check failed. Never raises: the original error must still show."""
    text = _failure_text(e)
    try:
        if via == "teams":
            hook = os.getenv("CIBUS_TEAMS_WEBHOOK")
            if hook:
                notifier.send_teams(hook, text)
        elif via == "mac":
            notifier.notify_failure(text, sticky=style != "native")
    except Exception as ne:
        typer.echo(f"could not send failure notification: {type(ne).__name__}", err=True)


# ------------------------------------------------------------------ schedule
def _install_schedule() -> str:
    try:
        return schedule.install()
    except schedule.ScheduleError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from None


@app.command("schedule-install")
def schedule_install(
    time: str | None = typer.Option(None, help="HH:MM local time"),
    workdays: str | None = typer.Option(None),
    skip_holidays: bool | None = typer.Option(None, "--skip-holidays/--no-skip-holidays"),
    notify_threshold: str | None = typer.Option(None, "--notify-threshold",
                                                   help="NIS/day you must need before notifying, or 'always'"),
    via: str | None = typer.Option(None, "--via"),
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
        raise typer.Exit(2) from None
    config.update(time=time, workdays=workdays, skip_holidays=skip_holidays,
                  notify_threshold=thr, via=via)
    typer.echo("installed: " + _install_schedule())
    if run_now:
        typer.echo("your current state:")
        subprocess.run([schedule.exe(), "check", "--notify", "--notify-threshold", "0", "--force"])


@app.command("schedule-remove")
def schedule_remove():
    """Remove the daily job."""
    schedule.remove()
    typer.echo("removed")


# ------------------------------------------------------------------ setup / config / password
def _save_password(user: str, pw: str) -> None:
    try:
        config.keychain_set(user, pw)
    except RuntimeError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from None


@app.command()
def setup(
    skip_login: bool = typer.Option(False, help="Don't open the browser login"),
    skip_schedule: bool = typer.Option(False, help="Don't install the daily job"),
):
    """Guided first-time setup (safe to re-run)."""
    cfg = {**config.DEFAULTS, **config.load()}
    if not CHROME.exists() and not config.IS_WIN:  # Windows: Chrome can live in several places; Playwright finds it
        typer.echo(f"Google Chrome not found at {CHROME}. Install it first: https://www.google.com/chrome/")
        raise typer.Exit(1)

    typer.echo("== Cibus budget setup ==")
    user = typer.prompt("Cibus username (email / phone)", default=cfg.get("user") or None)
    pw = typer.prompt("Cibus password (hidden; Enter = keep current)", hide_input=True,
                      default="", show_default=False)
    if pw:
        _save_password(user, pw)
    elif not config.keychain_get(user):
        typer.echo("No password stored for this user. Run: cibus-budget-pace password")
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
        "Notify only when you must spend at least this many NIS per day (50 = notice)",
        default=cfg["notify_threshold"] or 50))
    cfg["notify_threshold"] = int(thr) if float(thr).is_integer() else thr
    both = typer.confirm("Skip Purim and Hanukkah days?", default=cfg["skip_purim"] and cfg["skip_hanukkah"])
    cfg.update(skip_purim=both, skip_hanukkah=both)
    h, m = str(cfg["time"]).split(":")
    cfg["time"] = f"{int(h):02d}:{int(m):02d}"
    parse_workdays(cfg["workdays"])  # validate
    config.save(cfg)
    config.bootstrap()
    typer.echo(f"\nSaved settings: {config.FILE}\nPassword: {STORE} (item '{config.SERVICE}')")

    if not skip_login:
        typer.echo("\nChrome will open. Log in and enter the OTP code there.")
        fetch.login()
    if not skip_schedule:
        typer.echo("\ninstalled: " + _install_schedule())
    typer.echo("\nYour current state:")
    subprocess.run([schedule.exe(), "check"] + ([] if skip_schedule else ["--notify", "--notify-threshold", "0", "--force"]))
    typer.echo("\nDone. Change anything later: cibus-budget-pace config show")


@app.command()
def password():
    """Change the stored Cibus password."""
    user = config.load().get("user")
    if not user:
        typer.echo("No user yet. Run: cibus-budget-pace setup")
        raise typer.Exit(1)
    _save_password(user, typer.prompt(f"New password for {user}", hide_input=True))
    typer.echo("saved")


@config_app.command("show")
def config_show():
    """Show settings and where everything is stored."""
    cfg = {**config.DEFAULTS, **config.load()}
    user = cfg.get("user", "(not set)")
    has_pw = bool(cfg.get("user")) and config.keychain_get(cfg["user"]) is not None
    typer.echo(f"settings file : {config.FILE}")
    typer.echo(f"username      : {user}   (change: cibus-budget-pace config set user NAME)")
    typer.echo(f"password      : {'stored' if has_pw else 'NOT stored'} in {STORE}, item "
               f"'{config.SERVICE}'   (change: cibus-budget-pace password)")
    typer.echo(f"session       : {config.HOME / 'token'}  (renew: cibus-budget-pace login)")
    typer.echo(f"daily job     : {'installed' if schedule.is_installed() else 'not installed'}  log: {config.HOME / 'run.log'}")
    typer.echo("settings:")
    for k in config.DEFAULTS:
        typer.echo(f"  {k:13} = {cfg[k]}")
    typer.echo("change one: cibus-budget-pace config set KEY VALUE   (e.g. config set time 08:45)")


@config_app.command("set")
def config_set(key: str, value: str):
    """Change a setting. Changing time/workdays also updates the daily job."""
    key = config.LEGACY_KEYS.get(key, key)
    try:
        v = config.coerce(key, value)
    except ValueError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2) from None
    config.update(**{key: v})
    typer.echo(f"{key} = {v}")
    if key in ("time", "workdays") and schedule.is_installed():
        typer.echo("daily job updated: " + _install_schedule())


@app.command()
def uninstall(purge: bool = typer.Option(False, help="Also delete settings, session and saved password")):
    """Remove the daily job (and with --purge, all saved data)."""
    schedule_remove()
    if purge:
        user = config.load().get("user")
        if user:
            config.keychain_delete(user)
        shutil.rmtree(config.HOME, ignore_errors=True)
        typer.echo(f"deleted {config.HOME} and the saved password")
    typer.echo("to remove the program: uv tool uninstall cibus-budget-pace")

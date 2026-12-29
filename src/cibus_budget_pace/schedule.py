"""Daily job: launchd on macOS, a systemd user timer on Linux, Task Scheduler on Windows."""
from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from pathlib import Path

from . import config
from .calc import parse_workdays

LABEL = "com.cibus-budget-pace.daily"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
UNIT = "cibus-budget-pace"
UNIT_DIR = Path.home() / ".config" / "systemd" / "user"
_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]  # python weekday() order


class ScheduleError(Exception):
    """Job could not be installed (message is safe to show the user)."""


def exe() -> str:
    return str(Path(sys.executable).parent / ("cibus-budget-pace.exe" if config.IS_WIN else "cibus-budget-pace"))


def build_plist(cfg: dict, program: str, home: Path) -> dict:
    """Pure: launchd job definition from settings. All other settings come from config.toml at run time."""
    hh, mm = (int(x) for x in str(cfg["time"]).split(":"))
    log = home / "run.log"
    return {
        "Label": LABEL,
        "ProgramArguments": [program, "check", "--notify"],
        "WorkingDirectory": str(home),
        "StartCalendarInterval": [
            {"Weekday": (d + 1) % 7, "Hour": hh, "Minute": mm}
            for d in sorted(parse_workdays(cfg["workdays"]))
        ],
        "StandardOutPath": str(log),
        "StandardErrorPath": str(log),
    }


def build_units(cfg: dict, program: str, home: Path) -> tuple[str, str]:
    """Pure: systemd (service, timer) unit texts from settings."""
    hh, mm = (int(x) for x in str(cfg["time"]).split(":"))
    days = ",".join(_DAYS[d] for d in sorted(parse_workdays(cfg["workdays"])))
    log = home / "run.log"
    service = (f"[Unit]\nDescription=Cibus budget check\n\n[Service]\nType=oneshot\n"
               f"WorkingDirectory={home}\nExecStart={program} check --notify\n"
               f"StandardOutput=append:{log}\nStandardError=append:{log}\n")
    timer = (f"[Unit]\nDescription=Cibus budget daily check\n\n[Timer]\n"
             f"OnCalendar={days} *-*-* {hh:02d}:{mm:02d}:00\nPersistent=true\n\n"
             f"[Install]\nWantedBy=timers.target\n")
    return service, timer


def _systemctl(*args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)
    except FileNotFoundError:
        raise ScheduleError("systemctl not found. Use cron instead, see the README.") from None


TASK = "cibus-budget-pace"
_WIN_DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def build_schtasks(cfg: dict, script: Path) -> list[str]:
    """Pure: `schtasks /Create` arguments (weekly, on the chosen days)."""
    hh, mm = (int(x) for x in str(cfg["time"]).split(":"))
    days = ",".join(_WIN_DAYS[d] for d in sorted(parse_workdays(cfg["workdays"])))
    return ["schtasks", "/Create", "/F", "/TN", TASK, "/SC", "WEEKLY", "/D", days,
            "/ST", f"{hh:02d}:{mm:02d}", "/TR", f'"{script}"']


def _install_windows(cfg: dict) -> str:
    config.HOME.mkdir(parents=True, exist_ok=True)
    script = config.HOME / "run.cmd"  # keeps the schtasks command short and handles the log redirect
    script.write_text(f'@echo off\r\ncd /d "{config.HOME}"\r\n"{exe()}" check --notify >> "{config.HOME / "run.log"}" 2>&1\r\n')
    try:
        r = subprocess.run(build_schtasks(cfg, script), capture_output=True, text=True)
    except FileNotFoundError:
        raise ScheduleError("schtasks not found.") from None
    if r.returncode != 0:
        raise ScheduleError(f"schtasks failed: {(r.stderr or r.stdout).strip()[:200]}")
    return f"daily {cfg['time']} on {cfg['workdays']}. log: {config.HOME / 'run.log'}"


def _install_linux(cfg: dict) -> str:
    service, timer = build_units(cfg, exe(), config.HOME)
    config.HOME.mkdir(parents=True, exist_ok=True)
    UNIT_DIR.mkdir(parents=True, exist_ok=True)
    (UNIT_DIR / f"{UNIT}.service").write_text(service)
    (UNIT_DIR / f"{UNIT}.timer").write_text(timer)
    for args in (("daemon-reload",), ("enable", "--now", f"{UNIT}.timer"), ("restart", f"{UNIT}.timer")):
        r = _systemctl(*args)
        if r.returncode != 0:
            raise ScheduleError(f"systemctl {args[0]} failed: {(r.stderr or r.stdout).strip()[:200]}")
    return f"daily {cfg['time']} on {cfg['workdays']}. log: {config.HOME / 'run.log'}"


def install() -> str:
    """(Re)install the job from config.toml. Returns a one-line summary."""
    cfg = {**config.DEFAULTS, **config.load()}
    if config.IS_WIN:
        return _install_windows(cfg)
    if not config.IS_MAC:
        return _install_linux(cfg)
    plist = build_plist(cfg, exe(), config.HOME)
    config.HOME.mkdir(parents=True, exist_ok=True)
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    with PLIST.open("wb") as f:
        plistlib.dump(plist, f)
    gui = f"gui/{os.getuid()}"
    try:
        subprocess.run(["launchctl", "bootout", gui, str(PLIST)], capture_output=True)
        r = subprocess.run(["launchctl", "bootstrap", gui, str(PLIST)], capture_output=True, text=True)
    except FileNotFoundError:
        raise ScheduleError("launchctl not found. The daily job needs macOS.") from None
    if r.returncode != 0:
        raise ScheduleError(f"launchctl bootstrap failed: {(r.stderr or r.stdout).strip()[:200]}")
    return f"daily {cfg['time']} on {cfg['workdays']}. log: {config.HOME / 'run.log'}"


def remove() -> None:
    if config.IS_WIN:
        subprocess.run(["schtasks", "/Delete", "/F", "/TN", TASK], capture_output=True)
        (config.HOME / "run.cmd").unlink(missing_ok=True)
        return
    if not config.IS_MAC:
        try:
            _systemctl("disable", "--now", f"{UNIT}.timer")
        except ScheduleError:
            pass
        for ext in ("service", "timer"):
            (UNIT_DIR / f"{UNIT}.{ext}").unlink(missing_ok=True)
        try:
            _systemctl("daemon-reload")
        except ScheduleError:
            pass
        return
    try:
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(PLIST)], capture_output=True)
    except FileNotFoundError:
        pass  # not macOS: nothing was loaded
    PLIST.unlink(missing_ok=True)


def is_installed() -> bool:
    if config.IS_WIN:
        return subprocess.run(["schtasks", "/Query", "/TN", TASK], capture_output=True).returncode == 0
    return PLIST.exists() if config.IS_MAC else (UNIT_DIR / f"{UNIT}.timer").exists()

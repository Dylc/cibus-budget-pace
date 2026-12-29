"""Daily launchd job (macOS): build the plist, load it, remove it."""
from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from pathlib import Path

from . import config
from .calc import parse_workdays

LABEL = "com.cibus-budget.daily"
PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


class ScheduleError(Exception):
    """Job could not be installed (message is safe to show the user)."""


def exe() -> str:
    return str(Path(sys.executable).parent / "cibus-budget")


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


def install() -> str:
    """(Re)install the job from config.toml. Returns a one-line summary."""
    cfg = {**config.DEFAULTS, **config.load()}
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
    try:
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}", str(PLIST)], capture_output=True)
    except FileNotFoundError:
        pass  # not macOS: nothing was loaded
    PLIST.unlink(missing_ok=True)


def is_installed() -> bool:
    return PLIST.exists()

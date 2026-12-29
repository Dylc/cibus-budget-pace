"""User config (~/.cibus-budget-pace/config.toml) + password in the macOS Keychain (Linux: libsecret, Windows: Credential Manager).
Precedence: real env vars > .env > config.toml > built-in defaults."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tomllib
from datetime import date
from pathlib import Path

from .calc import parse_workdays

HOME = Path(os.getenv("CIBUS_HOME", Path.home() / ".cibus-budget-pace"))
_OLD_HOME = Path.home() / ".cibus-budget"
if "CIBUS_HOME" not in os.environ and _OLD_HOME.is_dir() and not HOME.exists():
    _OLD_HOME.rename(HOME)  # migrate from the pre-rename name
FILE = HOME / "config.toml"
SERVICE = os.getenv("CIBUS_KEYCHAIN_SERVICE", "cibus-budget-pace")
IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"

DEFAULTS: dict = {
    "max_per_day": 100,
    "workdays": "sun,mon,tue,wed,thu",
    "skip_holidays": False,
    "skip_purim": True,
    "skip_hanukkah": True,
    "off_dates": "",
    "time": "10:30",
    "notice": 50,    # need/day (NIS) from which you get a notice
    "warning": 80,
    "critical": 0,   # 0 = your max per day
    "notify_threshold": 50,  # notify only if you need >= this NIS/day. 0 = always
    "via": "mac",
    "notify_style": "hybrid",  # hybrid | native | popup
}
ENV_MAP = {
    "user": "CIBUS_USER", "max_per_day": "CIBUS_MAX_PER_DAY", "workdays": "CIBUS_WORKDAYS",
    "skip_holidays": "CIBUS_SKIP_HOLIDAYS", "skip_purim": "CIBUS_SKIP_PURIM",
    "skip_hanukkah": "CIBUS_SKIP_HANUKKAH", "off_dates": "CIBUS_OFF_DATES", "time": "CIBUS_TIME", "notice": "CIBUS_NOTICE",
    "warning": "CIBUS_WARNING", "critical": "CIBUS_CRITICAL", "notify_threshold": "CIBUS_NOTIFY_THRESHOLD", "via": "CIBUS_NOTIFY_VIA",
    "notify_style": "CIBUS_NOTIFY_STYLE",
}


LEGACY_KEYS = {"light": "notice", "strong": "warning"}  # old names, still read from config.toml


def load() -> dict:
    if not FILE.exists():
        return {}
    cfg = tomllib.loads(FILE.read_text())
    for old, new in LEGACY_KEYS.items():
        if old in cfg:
            cfg.setdefault(new, cfg[old])
            del cfg[old]
    return cfg


def write_private(path: Path, text: str) -> None:
    """Write a file that only the owner can read. Created 0600 from the start (no window with
    default permissions) and swapped in atomically, so a reader never sees a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        if hasattr(os, "fchmod"):  # not on Windows
            os.fchmod(fd, 0o600)  # in case a stale tmp file existed with other permissions
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def save(cfg: dict) -> None:
    lines = ["# cibus-budget-pace config. Edit freely, or use: cibus-budget-pace config set KEY VALUE"]
    for k, v in cfg.items():
        lines.append(f"{k} = {str(v).lower() if isinstance(v, bool) else json.dumps(v)}")
    write_private(FILE, "\n".join(lines) + "\n")


CHOICES = {"via": ("mac", "teams"), "notify_style": ("hybrid", "native", "popup")}


def _norm_time(raw: str) -> str:
    try:
        h, m = raw.strip().split(":")
        h, m = int(h), int(m)
    except ValueError:
        raise ValueError(f"bad time {raw!r}; use HH:MM, e.g. 08:45") from None
    if not (0 <= h <= 23 and 0 <= m <= 59):
        raise ValueError(f"bad time {raw!r}; hour 0-23, minute 0-59")
    return f"{h:02d}:{m:02d}"


def coerce(key: str, raw: str):
    """Parse and validate a setting. Raises ValueError with a short message."""
    key = LEGACY_KEYS.get(key, key)
    if key not in ENV_MAP:
        raise ValueError(f"unknown key {key!r}; valid: {', '.join(ENV_MAP)}")
    raw = raw.strip()
    if key == "notify_threshold" and raw.lower() == "always":
        return 0
    if key == "time":
        return _norm_time(raw)
    if key == "workdays":
        parse_workdays(raw)
        return raw.lower()
    if key == "off_dates":
        try:
            for part in filter(None, (p.strip() for p in raw.split(","))):
                date.fromisoformat(part)
        except ValueError:
            raise ValueError(f"bad off_dates {raw!r}; use YYYY-MM-DD,YYYY-MM-DD") from None
        return raw
    if key in CHOICES:
        v = raw.lower()
        if v not in CHOICES[key]:
            raise ValueError(f"bad {key} {raw!r}; use {' | '.join(CHOICES[key])}")
        return v
    default = DEFAULTS.get(key, "")
    if isinstance(default, bool):
        v = raw.lower()
        if v not in ("1", "true", "yes", "on", "0", "false", "no", "off"):
            raise ValueError(f"bad {key} {raw!r}; use true|false")
        return v in ("1", "true", "yes", "on")
    if isinstance(default, int):
        try:
            n = float(raw)
        except ValueError:
            raise ValueError(f"bad {key} {raw!r}; need a number") from None
        if n < 0:
            raise ValueError(f"bad {key} {raw!r}; must be >= 0")
        return int(n) if n.is_integer() else n
    return raw


def update(**kv) -> dict:
    cfg = load()
    cfg.update({k: v for k, v in kv.items() if v is not None})
    save(cfg)
    return cfg


def bootstrap() -> None:
    """Fill os.environ: .env files first, then config.toml (setdefault => env wins)."""
    for f in (Path(".env"), HOME / ".env"):
        if f.exists():
            for line in f.read_text().splitlines():
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip("'\""))
    for k, v in load().items():
        if k in ENV_MAP:
            os.environ.setdefault(ENV_MAP[k], str(v).lower() if isinstance(v, bool) else str(v))


# ---- Keychain (macOS `security` CLI, no extra dependency) ----
def _q(s: str) -> str:
    """Quote one word for `security -i` (it parses its stdin like a shell line)."""
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def keychain_get(user: str) -> str | None:
    if IS_WIN:
        from . import winapi
        return winapi.cred_get(SERVICE, user)
    if not IS_MAC:
        return _secret_get(user)
    # -g (not -w): -w prints non-ASCII passwords as hex. -g gives the exact bytes as 0x... then.
    r = subprocess.run(["security", "find-generic-password", "-s", SERVICE, "-a", user, "-g"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return None
    for line in r.stderr.splitlines():
        if line.startswith("password: 0x"):
            return bytes.fromhex(line.split()[1][2:]).decode("utf-8", "replace")
        if line.startswith('password: "') and line.endswith('"'):
            return line[len('password: "'):-1]
    return None


def keychain_set(user: str, password: str) -> None:
    """Store the password. It goes to `security -i` on stdin, never as an argument, so it
    can't be seen in `ps` while the command runs."""
    if any(c in password + user for c in "\n\r\0"):
        raise ValueError("user and password can't contain line breaks")
    if IS_WIN:
        from . import winapi
        return winapi.cred_set(SERVICE, user, password)
    if not IS_MAC:
        return _secret_set(user, password)
    cmd = f"add-generic-password -U -s {_q(SERVICE)} -a {_q(user)} -w {_q(password)}\n"
    r = subprocess.run(["security", "-i"], input=cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"could not save to Keychain: {r.stderr.strip()[:120]}")


def keychain_delete(user: str) -> None:
    if IS_WIN:
        from . import winapi
        return winapi.cred_delete(SERVICE, user)
    if not IS_MAC:
        return _secret_delete(user)
    subprocess.run(["security", "delete-generic-password", "-s", SERVICE, "-a", user],
                   capture_output=True)


# ---- Linux: libsecret via `secret-tool` (GNOME Keyring / KWallet), no extra Python dependency ----
NO_SECRET_TOOL = ("secret-tool not found. Install it (Debian/Ubuntu: sudo apt install libsecret-tools), "
                  "or set CIBUS_USER and CIBUS_PASS in ~/.cibus-budget-pace/.env (chmod 600).")


def _secret_get(user: str) -> str | None:
    try:
        r = subprocess.run(["secret-tool", "lookup", "service", SERVICE, "account", user],
                           capture_output=True, text=True)
    except FileNotFoundError:
        return None
    return r.stdout if r.returncode == 0 and r.stdout else None


def _secret_set(user: str, password: str) -> None:
    """Password goes on stdin, never as an argument."""
    try:
        r = subprocess.run(["secret-tool", "store", f"--label={SERVICE}", "service", SERVICE, "account", user],
                           input=password, capture_output=True, text=True)
    except FileNotFoundError:
        raise RuntimeError(NO_SECRET_TOOL) from None
    if r.returncode != 0:
        raise RuntimeError(f"could not save to keyring: {r.stderr.strip()[:120]}")


def _secret_delete(user: str) -> None:
    try:
        subprocess.run(["secret-tool", "clear", "service", SERVICE, "account", user], capture_output=True)
    except FileNotFoundError:
        pass

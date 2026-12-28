"""User config (~/.cibus-budget/config.toml) + password in macOS Keychain.
Precedence: real env vars > .env > config.toml > built-in defaults."""
from __future__ import annotations

import json
import os
import subprocess
import tomllib
from pathlib import Path

HOME = Path(os.getenv("CIBUS_HOME", Path.home() / ".cibus-budget"))
FILE = HOME / "config.toml"
SERVICE = os.getenv("CIBUS_KEYCHAIN_SERVICE", "cibus-budget")

DEFAULTS: dict = {
    "max_per_day": 100,
    "workdays": "sun,mon,tue,wed,thu",
    "skip_holidays": False,
    "skip_purim": True,
    "skip_hanukkah": True,
    "off_dates": "",
    "time": "10:30",
    "light": 50,
    "strong": 80,
    "min_level": "ok",
    "via": "mac",
}
ENV_MAP = {
    "user": "CIBUS_USER", "max_per_day": "CIBUS_MAX_PER_DAY", "workdays": "CIBUS_WORKDAYS",
    "skip_holidays": "CIBUS_SKIP_HOLIDAYS", "skip_purim": "CIBUS_SKIP_PURIM",
    "skip_hanukkah": "CIBUS_SKIP_HANUKKAH", "off_dates": "CIBUS_OFF_DATES", "time": "CIBUS_TIME", "light": "CIBUS_LIGHT",
    "strong": "CIBUS_STRONG", "min_level": "CIBUS_MIN_LEVEL", "via": "CIBUS_NOTIFY_VIA",
}


def load() -> dict:
    if not FILE.exists():
        return {}
    return tomllib.loads(FILE.read_text())


def save(cfg: dict) -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    lines = ["# cibus-budget config. Edit freely, or use: cibus-budget config set KEY VALUE"]
    for k, v in cfg.items():
        lines.append(f"{k} = {str(v).lower() if isinstance(v, bool) else json.dumps(v)}")
    FILE.write_text("\n".join(lines) + "\n")
    FILE.chmod(0o600)


def coerce(key: str, raw: str):
    if key not in ENV_MAP:
        raise ValueError(f"unknown key {key!r}; valid: {', '.join(ENV_MAP)}")
    default = DEFAULTS.get(key, "")
    if isinstance(default, bool):
        return raw.strip().lower() in ("1", "true", "yes", "on")
    if isinstance(default, int):
        return int(float(raw))
    return raw.strip()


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
def keychain_get(user: str) -> str | None:
    r = subprocess.run(["security", "find-generic-password", "-s", SERVICE, "-a", user, "-w"],
                       capture_output=True, text=True)
    return r.stdout.rstrip("\n") if r.returncode == 0 else None


def keychain_set(user: str, password: str) -> None:
    subprocess.run(["security", "add-generic-password", "-U", "-s", SERVICE, "-a", user, "-w", password],
                   check=True, capture_output=True)


def keychain_delete(user: str) -> None:
    subprocess.run(["security", "delete-generic-password", "-s", SERVICE, "-a", user],
                   capture_output=True)

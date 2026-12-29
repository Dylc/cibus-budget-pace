# AGENTS.md

Guidance for AI coding agents working in this repo. User-facing docs are in `README.md`.

## What this is

`cibus-budget-pace` is a macOS, Linux and Windows CLI. It fetches the remaining Cibus (Pluxee Israel) budget, counts the
working days left this month, and warns if the user can't spend it all at their max per day.
A daily job (`launchd` on macOS, systemd user timer on Linux, Task Scheduler on Windows) runs it and shows a notification. Python 3.11+, installed with `uv tool install`.

## Commands

    python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
    .venv/bin/pytest                       # unit tests
    .venv/bin/ruff check src tests scripts # lint (config in pyproject.toml)
    .venv/bin/cibus-budget-pace check --balance 60            # no network
    .venv/bin/cibus-budget-pace check --simulate critical --notify --notify-threshold 0

## Layout

    src/cibus_budget_pace/
      calc.py     pure math: working days, off days (holidays/Purim/Hanukkah), levels. No I/O. Tested.
      config.py   ~/.cibus-budget-pace/config.toml, .env loading, password store (`security` on macOS, `secret-tool` on Linux)
      winapi.py   Windows only: Credential Manager (ctypes), toast, message box
      fetch.py    login (visible Chrome) + headless auto-login + balance API call
      notify.py   desktop notification (osascript / notify-send), popup (JXA on macOS, zenity on Linux), Teams webhook
      cli.py      typer commands: check, login, setup, password, config, schedule-*, uninstall
    scripts/inspect_session.py   debugging helper, prints cookie names only

## How it works (non-obvious parts)

- **No official API.** `fetch.py` uses the internal API the Pluxee web app uses:
  `GET https://api.consumers.pluxee.co.il/api/prx_user_info.py?version=0`, field `budget_balance`.
  It can change without notice.
- **Auth:** after login the site sets a cookie named `token_<uuid>` (not `token`). The request needs
  cookie `token=<value>` **and** header `application-id: <uuid in UPPERCASE>`. Without the header the
  API returns `code 726 "Empty values is not permitted"`.
- **Token lasts 24h.** On failure `fetch_balance` calls `auto_login()`: headless Chrome, fills the
  login form with the stored username/password, using the saved browser profile. A "remember device"
  cookie (~30 days) skips the OTP. When it expires auto-login fails and the user must run `login`.
- **Login page:** `networkidle` never fires on `/login` (trackers). Use `domcontentloaded` +
  `wait_for_selector("#user")`. Form ids: `#user`, `#password`, `#remember-me-checkbox`, button "כניסה".
- **Chrome:** uses the real installed Chrome (`channel="chrome"`) with automation flags off.
  Bundled Chromium is only a fallback; it was flagged as a bot during manual testing.
- **Config priority:** CLI option > env var > `.env` > `config.toml` > default. `cli._main` calls
  `config.bootstrap()` in the Typer callback so env vars exist before options are parsed.
- **Levels** come from NIS needed per day (`balance / days_left`): `notice` >= 50, `warning` >= 80,
  `critical` >= `critical` setting (0 = max per day). Levels were `ok/light/strong/danger` before; old names are
  still accepted (config keys `light`/`strong`, options `--light/--strong`, `--simulate`). Notify only if
  `need >= notify_threshold` (0 = always) or level is critical.
- **Notification styles** (`notify_style`): `hybrid` (default: banner for info/notice, sticky popup for
  warning/critical), `native`, `popup`. The popup is a JXA/AppKit window; the pid is stored in
  `~/.cibus-budget-pace/popup.pid` so a new popup replaces an unclosed one.
- **Schedule (Linux):** `schedule-install` writes `~/.config/systemd/user/cibus-budget-pace.{service,timer}` and enables the timer.
- **Schedule (macOS):** `schedule-install` writes `~/Library/LaunchAgents/com.cibus-budget-pace.daily.plist`
  (fixed label). Time/workdays come from `config.toml`; the job runs `check --notify` in `~/.cibus-budget-pace`.

## Rules

- **Never print, log, commit or paste secrets.** The password lives only in the macOS Keychain (item
  `cibus-budget-pace`) or the user's own `.env` (gitignored). Don't read `~/.cibus-budget-pace/token` or print cookie
  values. `scripts/inspect_session.py` prints names and lengths only; keep it that way.
- **Don't touch the user's real login or job while testing.** Use a sandbox:
  `CIBUS_HOME=/tmp/x CIBUS_KEYCHAIN_SERVICE=cibus-budget-pace-TEST`, and clean up the Keychain test item.
  `schedule-install` / `config set time` replace the real job (fixed label), so don't run them in tests.
  `setup --skip-login --skip-schedule` is safe in a sandbox.
- **Don't kill processes by name** (`pkill -f`). It matches your own shell. Track pids.
- Keep `calc.py` free of I/O and keep it covered by tests. Add a test for any change to level or
  working-day logic.
- Output stays short ("caveman mode"). Don't add chatty messages to `check`.
- Don't commit or push unless asked. The remote is `git@github.com:Dylc/cibus-budget-pace.git`, branch `master`.

## Limits of what you can verify

- You can't see the screen. Popup position and colors, and whether a banner appeared, need the user to confirm.
- `login` needs the user's OTP. A real fresh-machine test needs another Mac.
- The Linux code paths (`secret-tool`, `notify-send`, `zenity`, systemd timer) are unit-tested with mocks only; they have never run on a real Linux desktop. The Windows paths (`winapi.py`: Credential Manager via ctypes, PowerShell toast, MessageBox; `schtasks`) have only had their pure parts unit-tested, on a Mac. Teams delivery (`--via teams`)
  needs a Workflows webhook and has never been tested end to end.

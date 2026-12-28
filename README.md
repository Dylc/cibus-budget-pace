# cibus-budget

Checks your remaining Cibus (Pluxee) budget against the working days left this month
and warns you if you won't be able to spend it all.

    DANGER: 600 left, 4d. Need 150/d (max 100). 200 will be lost. SPEND NOW!

## Setup (macOS)

Needs Google Chrome.

    brew install uv                                   # once per machine
    uv tool install git+https://github.com/Dylc/cibus-budget.git
    cibus-budget setup                                # guided, takes ~2 minutes

`setup` asks for your Cibus username and password, daily time, max per day, working days and
and which holidays to skip. Then it opens Chrome so you can log in and enter the OTP code, runs a test check
and installs the daily reminder. Safe to re-run any time.

Update: `uv tool upgrade cibus-budget`. Remove: `cibus-budget uninstall --purge && uv tool uninstall cibus-budget`.

## Where is my username and password? How do I change them?

| what | where it is saved | how to change |
|---|---|---|
| username | `~/.cibus-budget/config.toml` | `cibus-budget config set user NEW_NAME` |
| password | macOS **Keychain** (Keychain Access app, search `cibus-budget`). Never in a plain file. | `cibus-budget password` |
| settings (time, max per day...) | `~/.cibus-budget/config.toml` | `cibus-budget config set KEY VALUE`, or edit the file |
| login session | `~/.cibus-budget/token` and `browser-profile/` | `cibus-budget login` |
| daily job log | `~/.cibus-budget/run.log` | |

`cibus-budget config show` prints all of this, with the current values.
Wrong password? Run `cibus-budget password`, then `cibus-budget check` to test.
Changed the username? Also run `cibus-budget password`, because the Keychain item belongs to the username.

## Change the daily time

    cibus-budget config set time 08:45

That updates the daily job right away. Same for `workdays`. Details per system:

<details>
<summary>macOS / Linux / Windows</summary>

**macOS** (supported)

    cibus-budget config set time 08:45         # or: cibus-budget schedule-install --time 08:45
    cibus-budget schedule-remove               # stop reminders

The job is a `launchd` agent: `~/Library/LaunchAgents/com.cibus-budget.daily.plist`.
If the laptop is asleep at that time, it runs when the laptop wakes up.

**Linux** (not supported yet: no desktop notification, no `setup`, and the Keychain is macOS only)

You can run the check yourself with Teams as the output. Set `CIBUS_USER`, `CIBUS_PASS` and
`CIBUS_TEAMS_WEBHOOK` as env vars, then edit your crontab with `crontab -e`:

    # minute hour * * days(0=Sun)   08:45, Sunday to Thursday
    45 8 * * 0-4  cibus-budget check --notify --via teams

To change the time, edit the first two numbers.

**Windows** (not supported yet, and untested)

Task Scheduler from a terminal (set the same env vars as above):

    schtasks /create /tn cibus-budget /sc weekly /d SUN,MON,TUE,WED,THU /st 08:45 ^
      /tr "cibus-budget check --notify --via teams"

To change the time: `schtasks /change /tn cibus-budget /st 09:30`.

</details>

## Commands

| command | what it does |
|---|---|
| `setup` | Guided first-time setup. Safe to re-run. |
| `check` | Fetch balance and print status. Exit code 1 on danger. |
| `login` | Visible login (handles 2FA / OTP). Run again when the OTP is needed. |
| `password` | Change the stored password. |
| `config show` / `config set KEY VALUE` | See or change settings. |
| `schedule-install` / `schedule-remove` | Install, update or remove the daily job. |
| `uninstall [--purge]` | Remove the job. `--purge` also deletes saved data and the Keychain password. |

## Settings

Set with `config set KEY VALUE`. Each one can also be an env var or a `check` option, and
`check` options win over everything.

| key | env var / `check` option | default | meaning |
|---|---|---|---|
| `max_per_day` | `CIBUS_MAX_PER_DAY` / `--max-per-day` | 100 | Most you can spend per day (NIS). |
| `workdays` | `CIBUS_WORKDAYS` / `--workdays` | sun,mon,tue,wed,thu | Days you spend on Cibus. |
| `skip_holidays` | `CIBUS_SKIP_HOLIDAYS` / `--skip-holidays` | false | Don't count official Israeli holidays (Pesach, Rosh Hashanah...). Off = they count as working days. |
| `skip_purim` | `CIBUS_SKIP_PURIM` / `--no-skip-purim` | **true** | Don't count Purim (14 Adar). |
| `skip_hanukkah` | `CIBUS_SKIP_HANUKKAH` / `--no-skip-hanukkah` | **true** | Don't count the 8 days of Hanukkah. |
| `off_dates` | `CIBUS_OFF_DATES` / `--off-dates` | | Your own days off, e.g. `2026-12-30,2027-01-05`. |
| `time` | `CIBUS_TIME` | 10:30 | Daily reminder time. |
| `light` | `CIBUS_LIGHT` / `--light` | 50 | Light warning when you need >= this per day. |
| `strong` | `CIBUS_STRONG` / `--strong` | 80 | Strong warning when you need >= this per day. |
| `min_level` | `CIBUS_MIN_LEVEL` / `--min-level` | ok | Notify only at this level or worse (`ok`, `light`, `strong`, `danger`). |
| `via` | `CIBUS_NOTIFY_VIA` / `--via` | mac | `mac` or `teams` (needs `CIBUS_TEAMS_WEBHOOK`). |
| `user` | `CIBUS_USER` | | Cibus username. |

Order of priority: command option > env var > `.env` file > `config.toml` > default.
Other `check` options: `--include-today/--exclude-today`, `--json`, `--balance N` (skip fetching),
`--simulate ok|light|strong|danger` (test a notification), `--debug`.

On a non-working day (weekend day, or any day skipped by the settings above) the daily job stays silent.

Example: count Purim and Hanukkah as normal days, but skip official holidays:

    cibus-budget config set skip_purim false
    cibus-budget config set skip_hanukkah false
    cibus-budget config set skip_holidays true

## Levels

Based on how much you need to spend per day to use up the budget.

| level | need per day | notification (macOS popup, top-right) |
|---|---|---|
| 🟢 ok | under 50 | Green, stays until you click OK. |
| 🟡 light | 50 or more | Yellow, stays until you click OK. |
| 🟠 strong | 80 or more | Orange, stays until you click OK. |
| 🔴 danger | max per day or more | Red, stays until you click OK. |

Test: `cibus-budget check --simulate danger --notify`.

## How login works

- `login` opens Chrome with a saved profile. You enter the OTP.
- The site token lasts 24 hours. When it expires, `check` logs in again by itself, headless, with your saved username and password.
- A "remember this device" cookie (about 30 days) skips the OTP. When it expires, the automatic login fails. Run `cibus-budget login` again.

## Development

    python3 -m venv .venv && .venv/bin/pip install -e '.[dev]' && .venv/bin/pytest

## Roadmap

- Linux (`notify-send`, systemd or cron) and Windows (toast, Task Scheduler) support.
- Teams delivery without per-user setup (Microsoft Graph, or an AWS Quick routine).
- Tell the user when the OTP is needed again.

# cibus-budget

macOS command-line tool that warns you before your Cibus (Pluxee Israel) meal budget goes unused at the end of the month.

![platform: macOS](https://img.shields.io/badge/platform-macOS-lightgrey)
![python: 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)

```text
DANGER: 600 left, 4d. Need 150/d (max 100). 200 will be lost. SPEND NOW!
```

| level | notification |
|---|---|
| 🟢 ok | <img src="docs/images/banner-ok.png" alt="ok notification" width="380"> |
| 🟡 light | <img src="docs/images/banner-light.png" alt="light warning notification" width="380"> |
| 🟠 strong | <img src="docs/images/popup-strong.png" alt="strong warning popup" width="380"> |
| 🔴 danger | <img src="docs/images/popup-danger.png" alt="danger popup" width="380"> |

## Why

Cibus budget has daily max. Unused part lost at month end. `cibus-budget` compares balance left with
working days left. Budget at risk: OS notification pops up while still time to spend.

> [!NOTE]
> No official Cibus API. Tool uses internal API of Pluxee web app. Can change without notice.

Not for you if Linux or Windows: macOS only (see [Q&A](#qa)).

## Installation

Needs macOS, Google Chrome and `uv`.

```bash
uv tool install git+https://github.com/Dylc/cibus-budget.git
cibus-budget setup    # guided, takes about 2 minutes
```

`setup` asks for your username, password and preferences, opens Chrome for the one-time login
(including the OTP), and installs the daily job. It is safe to run again.

## Quick start

Check your budget now:

```bash
cibus-budget check
```

```text
OK: 240 left, 12d. Need 20/d (max 100).
```

The exit code is `1` when you are in danger, `0` otherwise. Try a notification without touching real data:

```bash
cibus-budget check --simulate danger --notify --notify-threshold 0
```

After `setup`, the daily job runs `check --notify` at your chosen time and stays silent on days that
are not working days.

## Commands

| command | what it does |
|---|---|
| `setup` | Guided first-time setup. Safe to re-run. |
| `check` | Fetch the balance and print the status. Exit code 1 on danger. |
| `login` | Visible login (handles 2FA / OTP). Run again when the OTP is needed. |
| `password` | Change the stored password. |
| `config show` / `config set KEY VALUE` | See or change settings. |
| `schedule-install` / `schedule-remove` | Install, update or remove the daily job. |
| `uninstall [--purge]` | Remove the job. `--purge` also deletes saved data and the Keychain password. |

## Configuration

Set a value with `cibus-budget config set KEY VALUE`. Each setting can also be an environment
variable or a `check` option.

| key | env var / `check` option | default | meaning |
|---|---|---|---|
| `max_per_day` | `CIBUS_MAX_PER_DAY` / `--max-per-day` | `100` | Most you can spend per day (NIS). |
| `workdays` | `CIBUS_WORKDAYS` / `--workdays` | `sun,mon,tue,wed,thu` | Days you spend on Cibus. |
| `skip_holidays` | `CIBUS_SKIP_HOLIDAYS` / `--skip-holidays` | `false` | Don't count official Israeli holidays (Pesach, Rosh Hashanah...). Off = they count as working days. |
| `skip_purim` | `CIBUS_SKIP_PURIM` / `--no-skip-purim` | `true` | Don't count Purim (14 Adar). |
| `skip_hanukkah` | `CIBUS_SKIP_HANUKKAH` / `--no-skip-hanukkah` | `true` | Don't count the 8 days of Hanukkah. |
| `off_dates` | `CIBUS_OFF_DATES` / `--off-dates` | empty | Your own days off, e.g. `2026-12-30,2027-01-05`. |
| `time` | `CIBUS_TIME` | `10:30` | Daily reminder time. |
| `light` | `CIBUS_LIGHT` / `--light` | `50` | Light warning when you need at least this much per day. |
| `strong` | `CIBUS_STRONG` / `--strong` | `80` | Strong warning when you need at least this much per day. |
| `notify_threshold` | `CIBUS_NOTIFY_THRESHOLD` / `--notify-threshold` | `50` | Notify only when you need to spend at least this many NIS per day. `always` (or `0`) notifies every working day, even when all is fine. Danger always notifies. |
| `via` | `CIBUS_NOTIFY_VIA` / `--via` | `mac` | `mac` or `teams` (needs `CIBUS_TEAMS_WEBHOOK`). |
| `notify_style` | `CIBUS_NOTIFY_STYLE` / `--style` | `hybrid` | `hybrid`: banner for ok/light, sticky colored popup for strong/danger. `native`: banners only. `popup`: popups only. |
| `user` | `CIBUS_USER` | empty | Cibus username. |

Priority, highest first: `check` option, env var, `.env` file, `config.toml`, default.

Other `check` options: `--include-today/--exclude-today`, `--json`, `--balance N` (skip fetching),
`--simulate ok|light|strong|danger` (test a notification), `--debug`.

On a non-working day (a weekend day, or any day skipped by the settings above) the daily job stays silent.

## Notifications

Regular macOS notifications appear in the top-right corner:

```text
🟡 Cibus · Heads up
₪240 left · 4 working days
Spend about ₪60/day to use it all (max ₪100).
```

| level | need per day | title | sound |
|---|---|---|---|
| 🟢 ok | under 50 | All good | none |
| 🟡 light | 50 or more | Heads up | Tink |
| 🟠 strong | 80 or more | Warning | Sosumi |
| 🔴 danger | max per day or more | Spend now! | Basso |

By default nothing is shown while everything is fine (you need under 50 NIS/day).

- Always notify: `cibus-budget config set notify_threshold always`.
- Notify only from a higher level: `cibus-budget config set notify_threshold 80`.
- Danger always notifies.

Warning and danger stay until you close them (default `hybrid` style). Ok and light use a normal
banner. Strong and danger open a colored window in the top-right corner (sand, terracotta, brick red)
that stays until you click OK. An ignored popup is replaced by the next one, so they don't pile up.

> [!TIP]
> Want every notification to stay? Run `cibus-budget config set notify_style popup`, or keep `native`
> and set System Settings → Notifications → **Script Editor** to **Alerts**. Fonts and colors of
> banners are set by macOS.

If the daily check cannot read your balance (login expired, Cibus unreachable), you get a
"Check failed" notification instead of silence. Network and server errors are retried for about two
minutes first.

## Q&A

<details>
<summary>How do I update?</summary>

```bash
uv tool upgrade cibus-budget
```

Your settings, password, login session and daily job are kept. If the daily job ever stops
working after an update, run `cibus-budget schedule-install` to rewrite it.

</details>

<details>
<summary>How do I delete it?</summary>

```bash
cibus-budget uninstall --purge
uv tool uninstall cibus-budget
```

The first command removes the daily job, deletes `~/.cibus-budget` (settings, login session, browser
profile, log) and deletes the password from the macOS Keychain. The second removes the program.

Without `--purge`, `uninstall` only removes the daily job and keeps your data, which is useful if you
plan to reinstall.

</details>

<details>
<summary>Where are my username and password? How do I change them?</summary>

| what | where it is saved | how to change |
|---|---|---|
| username | `~/.cibus-budget/config.toml` | `cibus-budget config set user NEW_NAME` |
| password | macOS **Keychain** (Keychain Access app, search `cibus-budget`). Never in a plain file. | `cibus-budget password` |
| settings (time, max per day...) | `~/.cibus-budget/config.toml` | `cibus-budget config set KEY VALUE`, or edit the file |
| login session | `~/.cibus-budget/token` and `browser-profile/` | `cibus-budget login` |
| daily job log | `~/.cibus-budget/run.log` | |

`cibus-budget config show` prints all of this, with the current values.

- Wrong password? Run `cibus-budget password`, then `cibus-budget check` to test.
- Changed the username? Also run `cibus-budget password`, because the Keychain item belongs to the username.

</details>

<details>
<summary>How do I change the daily time?</summary>

```bash
cibus-budget config set time 08:45    # or: cibus-budget schedule-install --time 08:45
cibus-budget schedule-remove          # stop reminders
```

That updates the daily job right away. `workdays` works the same way. The job is a `launchd` agent:
`~/Library/LaunchAgents/com.cibus-budget.daily.plist`. If the laptop is asleep at that time, it runs
when the laptop wakes up.

</details>

<details>
<summary>Does this work on Linux? Mac? Windows?</summary>

- **macOS**: yes. This is the only supported system. It needs Google Chrome.
- **Linux**: not yet. There is no desktop notification and no `setup`, and the password is kept in the macOS Keychain. You can still run `check` yourself with cron and get the result in Teams.
- **Windows**: not yet, and untested. You can use Task Scheduler with Teams in the same way.

For Linux, set `CIBUS_USER`, `CIBUS_PASS` and `CIBUS_TEAMS_WEBHOOK` as environment variables, then
add a line with `crontab -e`:

```bash
# minute hour * * days(0=Sun)   08:45, Sunday to Thursday
45 8 * * 0-4  cibus-budget check --notify --via teams
```

To change the time, edit the first two numbers.

For Windows, set the same environment variables and use Task Scheduler from a terminal:

```bat
schtasks /create /tn cibus-budget /sc weekly /d SUN,MON,TUE,WED,THU /st 08:45 ^
  /tr "cibus-budget check --notify --via teams"
```

To change the time: `schtasks /change /tn cibus-budget /st 09:30`.

> [!WARNING]
> Teams delivery (`--via teams`) needs a Workflows webhook and has not been tested end to end.

</details>

<details>
<summary>How does login work?</summary>

- `login` opens Chrome with a saved profile. You enter the OTP.
- The site token lasts 24 hours. When it expires, `check` logs in again by itself, headless, with your saved username and password.
- A "remember this device" cookie (about 30 days) skips the OTP. When it expires, the automatic login fails and you get a "Cibus login needed" notification. Run `cibus-budget login` again.

</details>

## Contributing and license

Notes for contributors and AI coding agents are in [AGENTS.md](AGENTS.md). Run the tests with
`.venv/bin/pytest` and the linter with `.venv/bin/ruff check src tests scripts`.

No license has been chosen yet, so by default all rights are reserved.

# cibus-budget-pace

macOS, Linux and Windows command-line tool that warns you before your Cibus (Pluxee Israel) meal budget goes unused at the end of the month.

![platform: macOS, Linux and Windows](https://img.shields.io/badge/platform-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey)
![python: 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)

| level | notification |
|---|---|
| 🟢 info | <img src="docs/images/banner-info.png" alt="info notification" width="380"> |
| 🟡 notice | <img src="docs/images/banner-notice.png" alt="notice notification" width="380"> |
| 🟠 warning | <img src="docs/images/popup-warning.png" alt="warning popup" width="380"> |
| 🔴 critical | <img src="docs/images/popup-critical.png" alt="critical popup" width="380"> |

## Why

Cibus budget has daily max. Unused part lost at month end. `cibus-budget-pace` compares balance left with
working days left. Budget at risk: OS notification pops up while still time to spend.

> [!NOTE]
> No official Cibus API. Tool uses internal API of Pluxee web app. Can change without notice.

Works on macOS, Linux and Windows (see [Q&A](#qa)).

## Installation

```bash
uv tool install git+https://github.com/Dylc/cibus-budget-pace.git
cibus-budget-pace setup    # guided, takes about 2 minutes
```

## Quick start

Check your budget now:

```bash
cibus-budget-pace check
```

<img src="docs/images/banner-info.png" alt="info notification" width="380">

## Commands

<details>
<summary>All commands</summary>

| command | what it does |
|---|---|
| `setup` | Guided first-time setup. Safe to re-run. |
| `check` | Fetch the balance and print the status. |
| `login` | Visible login (handles 2FA / OTP). Run again when the OTP is needed. |
| `password` | Change the stored password. |
| `config show` / `config set KEY VALUE` | See or change settings. |
| `schedule-install` / `schedule-remove` | Install, update or remove the daily job. |
| `uninstall [--purge]` | Remove the job. `--purge` also deletes saved data and the Keychain password. |

</details>

## Configuration

<details>
<summary>All settings, examples and options</summary>

Set a value with `cibus-budget-pace config set KEY VALUE`. Each setting can also be an environment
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
| `notice` | `CIBUS_NOTICE` / `--notice` | `50` | Notice when you need at least this much per day. Old name: `light`. |
| `warning` | `CIBUS_WARNING` / `--warning` | `80` | Warning when you need at least this much per day. Old name: `strong`. |
| `critical` | `CIBUS_CRITICAL` / `--critical` | `0` | Critical when you need at least this much per day. `0` = your max per day. |
| `notify_threshold` | `CIBUS_NOTIFY_THRESHOLD` / `--notify-threshold` | `50` | Notify only when you need to spend at least this many NIS per day. `always` (or `0`) notifies every working day, even when all is fine. Critical always notifies. |
| `via` | `CIBUS_NOTIFY_VIA` / `--via` | `mac` | `mac` or `teams` (needs `CIBUS_TEAMS_WEBHOOK`). |
| `notify_style` | `CIBUS_NOTIFY_STYLE` / `--style` | `hybrid` | `hybrid`: banner for info/notice, sticky popup for warning/critical. `native`: banners only. `popup`: popups only. See [Notifications](#notifications). |
| `user` | `CIBUS_USER` | empty | Cibus username. |

Priority, highest first: `check` option, env var, `.env` file, `config.toml`, default.

Other `check` options: `--include-today/--exclude-today`, `--json`, `--balance N` (skip fetching),
`--simulate info|notice|warning|critical` (test a notification), `--debug`.

On a non-working day (a weekend day, or any day skipped by the settings above) the daily job stays silent.

</details>

## Notifications

Four levels, by how many NIS per day you must spend to use the whole budget. All cutoffs are
settings (see [Configuration](#configuration)), for example `cibus-budget-pace config set notice 40` or
`cibus-budget-pace config set critical 70`. They stay in order, and none counts above your max per day.
The screenshots below show the default `hybrid` style.

<table>
<tr><th>level</th><th>you need per day</th><th>title</th><th>sound</th></tr>
<tr><td>🟢 info</td><td>under `notice` (50)</td><td>All good</td><td>none</td></tr>
<tr><td colspan="4"><img src="docs/images/banner-info.png" alt="info notification" width="380"></td></tr>
<tr><td>🟡 notice</td><td>`notice` (50) or more</td><td>Heads up</td><td>Tink</td></tr>
<tr><td colspan="4"><img src="docs/images/banner-notice.png" alt="notice notification" width="380"></td></tr>
<tr><td>🟠 warning</td><td>`warning` (80) or more</td><td>Warning</td><td>Sosumi</td></tr>
<tr><td colspan="4"><img src="docs/images/popup-warning.png" alt="warning notification" width="380"></td></tr>
<tr><td>🔴 critical</td><td>`critical` (your max per day) or more</td><td>Spend now!</td><td>Basso</td></tr>
<tr><td colspan="4"><img src="docs/images/popup-critical.png" alt="critical notification" width="380"></td></tr>
</table>

By default nothing is shown while you are at info (you need under 50 NIS/day).

- Always notify: `cibus-budget-pace config set notify_threshold always`.
- Notify only from a higher level: `cibus-budget-pace config set notify_threshold 80`.
- Critical always notifies.

### Styles

Set with `cibus-budget-pace config set notify_style STYLE`.

| style | what you get |
|---|---|
| `hybrid` (**default**) | info and notice: normal macOS banner that disappears by itself. Warning and critical: popup that stays until you click OK. |
| `native` | Banners for all levels. |
| `popup` | Popups for all levels. |

**`hybrid`** (default)

<img src="docs/images/banner-info.png" alt="hybrid info" width="185"> <img src="docs/images/banner-notice.png" alt="hybrid notice" width="185"> <img src="docs/images/popup-warning.png" alt="hybrid warning" width="185"> <img src="docs/images/popup-critical.png" alt="hybrid critical" width="185">

**`native`**

<img src="docs/images/banner-info.png" alt="native info" width="185"> <img src="docs/images/banner-notice.png" alt="native notice" width="185"> <img src="docs/images/banner-warning.png" alt="native warning" width="185"> <img src="docs/images/banner-critical.png" alt="native critical" width="185">

**`popup`**

<img src="docs/images/popup-info.png" alt="popup info" width="185"> <img src="docs/images/popup-notice.png" alt="popup notice" width="185"> <img src="docs/images/popup-warning.png" alt="popup warning" width="185"> <img src="docs/images/popup-critical.png" alt="popup critical" width="185">

Banners disappear after a few seconds. A popup is a soft colored window in the top-right corner with
a white OK button. An ignored popup is replaced by the next one, so they don't pile up.

> [!TIP]
> Want every banner to stay? Run `cibus-budget-pace config set notify_style popup`, or keep `native`
> and set System Settings → Notifications → **Script Editor** to **Alerts**. Fonts and colors of
> banners are set by macOS.

If the daily check cannot read your balance (login expired, Cibus unreachable), you get a
"Check failed" notification instead of silence. Network and server errors are retried for about two
minutes first.

## Q&A

<details>
<summary>Does this work on Linux? Mac? Windows?</summary>

- **macOS**: yes. It needs Google Chrome.
- **Linux**: yes (desktop with systemd). It needs Google Chrome (`/opt/google/chrome/chrome`) and:
  `libnotify-bin` (`notify-send`, banners), `zenity` (sticky popup, optional: without it you get a
  notification that stays), `libsecret-tools` (`secret-tool`, password in GNOME Keyring/KWallet). The daily
  job is a systemd user timer (`systemctl --user status cibus-budget-pace.timer`). The colored popup is
  macOS only; on Linux the popup is a plain zenity dialog. `via mac` means "desktop notification" on both.
- **Windows**: yes, but untested on a real machine. It needs Google Chrome and Windows PowerShell 5.1
  (built in). The password is in Windows Credential Manager, banners are toasts, the popup is a
  message box, and the daily job is a Task Scheduler task named `cibus-budget-pace` (writes `run.cmd`).
  In Task Scheduler, tick "run on battery" if your laptop skips runs.

Without a desktop (a server) or without systemd, set `CIBUS_USER`, `CIBUS_PASS` and `CIBUS_TEAMS_WEBHOOK` as environment variables, then
add a line with `crontab -e`:

```bash
# minute hour * * days(0=Sun)   08:45, Sunday to Thursday
45 8 * * 0-4  cibus-budget-pace check --notify --via teams
```

To change the time, edit the first two numbers.

For Windows, set the same environment variables and use Task Scheduler from a terminal:

```bat
schtasks /create /tn cibus-budget-pace /sc weekly /d SUN,MON,TUE,WED,THU /st 08:45 ^
  /tr "cibus-budget-pace check --notify --via teams"
```

To change the time: `schtasks /change /tn cibus-budget-pace /st 09:30`.

> [!WARNING]
> Teams delivery (`--via teams`) needs a Workflows webhook and has not been tested end to end.

</details>
<details>
<summary>How do I check my budget now?</summary>

```bash
cibus-budget-pace check                  # fetch the balance and print the status
cibus-budget-pace check --notify         # also show the notification
cibus-budget-pace check --balance 60     # no network: use this balance
cibus-budget-pace check --json           # machine-readable output
```

Exit code is 1 when the level is critical. The daily job runs `check --notify` for you.

</details>
<details>
<summary>How do I preview the warnings?</summary>

`--simulate` fakes a level, so you see the real notification without waiting for your balance to drop:

```bash
cibus-budget-pace check --simulate info --notify --notify-threshold 0
cibus-budget-pace check --simulate notice --notify --notify-threshold 0
cibus-budget-pace check --simulate warning --notify --notify-threshold 0
cibus-budget-pace check --simulate critical --notify --notify-threshold 0
```

`--notify-threshold 0` makes sure it shows. Without a fetch, use `--balance` to try your own numbers,
for example `cibus-budget-pace check --balance 900 --notify --notify-threshold 0`. Try another look with
`--style native` or `--style popup`.

</details>
<details>
<summary>How do I get a notification every day, even when all is fine?</summary>

```bash
cibus-budget-pace config set notify_threshold always
```

Every working day you get a notification, with the "All good" banner when you need under 50 NIS/day.
`0` means the same as `always`. Back to the default: `cibus-budget-pace config set notify_threshold 50`.

Non-working days (weekend, holidays you skip, `off_dates`) stay silent. To test it once:
`cibus-budget-pace check --notify --notify-threshold 0`.

</details>
<details>
<summary>How do I change when I get notified (thresholds)?</summary>

You are notified when you need at least `notify_threshold` NIS per day, or when the level is critical.

```bash
cibus-budget-pace config set notify_threshold 80       # quiet: only warning and critical
cibus-budget-pace config set notify_threshold 50       # default
cibus-budget-pace config set notify_threshold always   # every working day, even when all is fine
```

To move the level cutoffs themselves:

```bash
cibus-budget-pace config set notice 40      # yellow from 40 NIS/day
cibus-budget-pace config set warning 65     # orange from 65
cibus-budget-pace config set critical 70    # red from 70 (0 = your max per day)
```

They stay in order, and none counts above your max per day. See `config show` for current values.

</details>
<details>
<summary>How do I change my max per day?</summary>

```bash
cibus-budget-pace config set max_per_day 60
```

Critical follows it when `critical` is `0`.

</details>
<details>
<summary>My work week is different (not Sunday to Thursday)</summary>

```bash
cibus-budget-pace config set workdays mon,tue,wed,thu,fri
cibus-budget-pace config set workdays sun,tue,wed          # hybrid: only office days
```

The daily job updates by itself. Days not listed are never counted and stay silent.

</details>
<details>
<summary>How do I skip holidays, Purim, Hanukkah or my vacation?</summary>

```bash
cibus-budget-pace config set skip_holidays true            # official Israeli holidays don't count
cibus-budget-pace config set skip_purim false              # count Purim as a working day
cibus-budget-pace config set skip_hanukkah false           # count Hanukkah days
cibus-budget-pace config set off_dates 2026-12-30,2027-01-05   # your own days off
```

</details>
<details>
<summary>How do I choose banner or popup?</summary>

```bash
cibus-budget-pace config set notify_style hybrid   # default: banner for info/notice, popup for warning/critical
cibus-budget-pace config set notify_style native   # banners only
cibus-budget-pace config set notify_style popup    # popups only
```

See [Styles](#styles) for screenshots.

</details>
<details>
<summary>How do I get messages in Teams instead of the desktop?</summary>

```bash
export CIBUS_TEAMS_WEBHOOK=https://...   # Workflows webhook URL
cibus-budget-pace config set via teams
```

Back to desktop: `cibus-budget-pace config set via mac`.

</details>
<details>
<summary>How do I try a setting once, without saving it?</summary>

A `check` option or env var beats the saved setting, only for that run:

```bash
cibus-budget-pace check --workdays mon,tue,wed,thu,fri --max-per-day 60
CIBUS_NOTIFY_STYLE=popup cibus-budget-pace check --notify
```

</details>
<details>
<summary>Where are my username and password? How do I change them?</summary>

| what | where it is saved | how to change |
|---|---|---|
| username | `~/.cibus-budget-pace/config.toml` | `cibus-budget-pace config set user NEW_NAME` |
| password | macOS **Keychain** (Keychain Access app, search `cibus-budget-pace`), on Linux the system keyring (`secret-tool lookup service cibus-budget-pace account YOUR_USER`), on Windows Credential Manager (entry `cibus-budget-pace:YOUR_USER`). Never in a plain file. | `cibus-budget-pace password` |
| settings (time, max per day...) | `~/.cibus-budget-pace/config.toml` | `cibus-budget-pace config set KEY VALUE`, or edit the file |
| login session | `~/.cibus-budget-pace/token` and `browser-profile/` | `cibus-budget-pace login` |
| daily job log | `~/.cibus-budget-pace/run.log` | |

`cibus-budget-pace config show` prints all of this, with the current values.

- Wrong password? Run `cibus-budget-pace password`, then `cibus-budget-pace check` to test.
- Changed the username? Also run `cibus-budget-pace password`, because the Keychain item belongs to the username.

</details>
<details>
<summary>Does it send my data anywhere?</summary>

No. It talks only to Pluxee (`consumers.pluxee.co.il` and `api.consumers.pluxee.co.il`), the same
servers the Cibus website uses. Your password goes only into the Pluxee login form. There is no
telemetry and no other server. The one optional exception is `--via teams`, which posts the status
text (not your password or token) to the webhook you set.

</details>
<details>
<summary>How does login work?</summary>

- `login` opens Chrome with a saved profile. You enter the OTP.
- The site token lasts 24 hours. When it expires, `check` logs in again by itself, headless, with your saved username and password.
- A "remember this device" cookie (about 30 days) skips the OTP. When it expires, the automatic login fails and you get a "Cibus login needed" notification. Run `cibus-budget-pace login` again.

</details>
<details>
<summary>I got no notification</summary>

Most often there is nothing to show: by default you are notified only when you need 50 NIS/day or
more (see [Notifications](#notifications)). Test it with:

```bash
cibus-budget-pace check --simulate critical --notify --notify-threshold 0
```

If that shows nothing either:

- Banners come from **Script Editor**. In System Settings → Notifications, allow it.
- Turn off Focus / Do Not Disturb, or allow Script Editor in it.
- Try `cibus-budget-pace config set notify_style popup`. A popup does not depend on notification settings.
- Check the log: `~/.cibus-budget-pace/run.log`.

If the check cannot read your balance, you get a "Check failed" or "Cibus login needed" notification
instead (see [How does login work?](#qa)).

</details>
<details>
<summary>How are days left counted?</summary>

Today counts, if it is a working day. Working days are `workdays` (default Sunday to Thursday),
minus Purim and Hanukkah (on by default) and, if you turn it on, official Israeli holidays
(`skip_holidays`). Add single dates with `off_dates`. Run `cibus-budget-pace config show` to see your
values.

Need per day = balance ÷ days left. That number decides the level.

</details>
<details>
<summary>How do I change the daily time?</summary>

```bash
cibus-budget-pace config set time 08:45    # or: cibus-budget-pace schedule-install --time 08:45
cibus-budget-pace schedule-remove          # stop reminders
```

That updates the daily job right away. `workdays` works the same way. The job is a `launchd` agent:
`~/Library/LaunchAgents/com.cibus-budget-pace.daily.plist`. If the laptop is asleep at that time, it runs
when the laptop wakes up. If the laptop is off all day, that day is skipped.

</details>
<details>
<summary>How do I update?</summary>

```bash
uv tool upgrade cibus-budget-pace
```

Your settings, password, login session and daily job are kept. If the daily job ever stops
working after an update, run `cibus-budget-pace schedule-install` to rewrite it.

</details>
<details>
<summary>How do I delete it?</summary>

```bash
cibus-budget-pace uninstall --purge
uv tool uninstall cibus-budget-pace
```

The first command removes the daily job, deletes `~/.cibus-budget-pace` (settings, login session, browser
profile, log) and deletes the password from the macOS Keychain. The second removes the program.

Without `--purge`, `uninstall` only removes the daily job and keeps your data, which is useful if you
plan to reinstall.

</details>

## Contributing and license

Notes for contributors and AI coding agents are in [AGENTS.md](AGENTS.md). Run the tests with
`.venv/bin/pytest` and the linter with `.venv/bin/ruff check src tests scripts`.

No license has been chosen yet, so by default all rights are reserved.

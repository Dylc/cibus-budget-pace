"""Post a short message to a Teams Workflows webhook (Adaptive Card payload)."""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import urllib.request

from . import config


def send_teams(webhook: str, text: str) -> None:
    payload = {
        "type": "message",
        "attachments": [{
            "contentType": "application/vnd.microsoft.card.adaptive",
            "content": {
                "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                "type": "AdaptiveCard", "version": "1.4",
                "body": [{"type": "TextBlock", "text": text, "wrap": True}],
            },
        }],
    }
    req = urllib.request.Request(webhook, data=json.dumps(payload).encode(),
                                 headers={"content-type": "application/json"})
    urllib.request.urlopen(req, timeout=30).read()


def mac_notify(text: str, title: str = "Cibus budget", sound: str | None = None,
               subtitle: str | None = None) -> None:
    """Native desktop notification (macOS: osascript, Linux: notify-send). Text passed as argv (no injection)."""
    if config.IS_WIN:
        from . import winapi
        return winapi.toast(title, f"{subtitle}\n{text}" if subtitle else text)
    if not config.IS_MAC:
        return _linux_notify(text, title, sound, subtitle)
    args, script = [text, title], "display notification (item 1 of argv) with title (item 2 of argv)"
    if subtitle:
        args.append(subtitle)
        script += f" subtitle (item {len(args)} of argv)"
    if sound:
        args.append(sound)
        script += f" sound name (item {len(args)} of argv)"
    subprocess.run(["osascript", "-e", "on run argv", "-e", script, "-e", "end run", *args],
                   check=True, timeout=30)


# ---- Linux: notify-send / zenity / canberra (all optional, from the desktop's own packages) ----
_LINUX_SOUND = {"Tink": "message", "Sosumi": "dialog-warning", "Basso": "dialog-error"}  # freedesktop sound ids


def _linux_sound(sound: str | None) -> None:
    exe = shutil.which("canberra-gtk-play")
    if sound and exe:
        subprocess.Popen([exe, "-i", _LINUX_SOUND.get(sound, "message")],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _linux_notify(text: str, title: str, sound: str | None, subtitle: str | None, sticky: bool = False) -> None:
    if not shutil.which("notify-send"):
        raise RuntimeError("notify-send not found. Install it (Debian/Ubuntu: sudo apt install libnotify-bin)")
    body = f"{subtitle}\n{text}" if subtitle else text
    urgency = "critical" if sound == "Basso" else "normal"
    cmd = ["notify-send", "-a", "Cibus budget", "-u", urgency]
    if sticky:
        cmd += ["-t", "0"]
    _linux_sound(sound)
    subprocess.run([*cmd, "--", title, body], check=True, timeout=30)


def _linux_alert(text: str, title: str, level: str, sound: str | None) -> None:
    """Sticky dialog until OK. zenity if installed, else a notification that never times out."""
    exe = shutil.which("zenity")
    if not exe:
        return _linux_notify(text, title, sound, None, sticky=True)
    kind = {"info": "--info", "notice": "--info", "warning": "--warning", "critical": "--error"}[level]
    _linux_sound(sound)
    proc = subprocess.Popen([exe, kind, "--no-markup", "--title", title.split(" ", 1)[-1], "--text", text,
                             "--ok-label", "OK", "--width", "380"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _track(proc, ok=(0, 1, -15))  # 1 = window closed with the X


_TITLES = {
    "info": "🟢 Cibus · All good",
    "notice": "🟡 Cibus · Heads up",
    "warning": "🟠 Cibus · Warning",
    "critical": "🔴 Cibus · Spend now!",
}
_SOUNDS = {"info": None, "notice": "Tink", "warning": "Sosumi", "critical": "Basso"}


def format_result(r) -> tuple[str, str, str]:
    """(title, subtitle, body) for a calc.Result. Short, one clear action."""
    days = f"{r.days_left} working day{'s' if r.days_left != 1 else ''}"
    sub = f"₪{r.balance:.0f} left · {days}"
    need, mx = f"₪{r.needed_per_day:.0f}", f"₪{r.max_per_day:.0f}"
    if r.days_left == 0:
        body = "No working days left this month." + (
            f" ₪{r.balance:.0f} will be lost." if r.balance > 0 else "")
    elif r.level == "critical":
        body = (f"You need {need}/day but your max is {mx}. ₪{r.leftover:.0f} will be lost."
                if r.leftover > 0 else
                f"You need {need}/day, your full max. Spend it all, every day." if r.needed_per_day >= r.max_per_day else
                f"You need {need}/day of your {mx} max. Spend it today.")
    elif r.level == "warning":
        body = f"You need {need}/day of your {mx} max. Almost no slack left."
    elif r.level == "notice":
        body = f"Spend about {need}/day to use it all (max {mx})."
    else:
        body = f"You're on track: about {need}/day (max {mx})."
    return _TITLES[r.level], sub, body


def notify_mac(r) -> None:
    title, sub, body = format_result(r)
    mac_notify(body, title, _SOUNDS[r.level], sub)


def mac_alert(text: str, title: str, style: str, sound: str | None = None) -> None:
    """Sticky dialog: stays on screen until user clicks OK (macOS can't color it; emoji+icon used)."""
    if sound:
        subprocess.Popen(["afplay", f"/System/Library/Sounds/{sound}.aiff"])
    subprocess.run(
        ["osascript",
         "-e", "on run argv",
         "-e", f'display alert (item 1 of argv) message (item 2 of argv) as {style} '
               'buttons {"OK"} default button "OK"',
         "-e", "end run", title, text],
        check=True, capture_output=True)  # no timeout: waits for click


_ALERT_STYLE = {"info": "informational", "notice": "informational", "warning": "warning", "critical": "critical"}


def _pidfile():
    return config.HOME / "popup.pid"


def _track(proc, ok: tuple = (0, -15)) -> None:
    """Remember the popup pid, wait for the click, forget it. -15 = replaced by a newer popup."""
    f = _pidfile()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(str(proc.pid))
    code = proc.wait()  # waits for click
    if f.exists() and f.read_text() == str(proc.pid):
        f.unlink(missing_ok=True)
    if code not in ok:
        raise RuntimeError(f"popup failed ({code})")


def close_old_popups() -> None:
    """An ignored popup from an earlier day would pile up; replace it (tracked by pid, not by name)."""
    f = _pidfile()
    try:
        pid = int(f.read_text())
        if config.IS_WIN:
            cmd = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                                 capture_output=True, text=True).stdout.lower()
        else:
            cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
        if "osascript" in cmd or "zenity" in cmd or "python" in cmd:
            os.kill(pid, signal.SIGTERM)
    except (OSError, ValueError):
        pass
    f.unlink(missing_ok=True)


def _popup(level: str, text: str, title: str) -> None:
    """Sticky window; replaces an unclosed one; falls back to a centered native dialog."""
    close_old_popups()
    if config.IS_WIN:
        from . import winapi
        return _track(subprocess.Popen(winapi.message_box_cmd(level, text, title.split(" ", 1)[-1]),
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
    if not config.IS_MAC:
        return _linux_alert(text, title, level, _SOUNDS[level])
    try:
        mac_popup(level, text, title.split(" ", 1)[1], _SOUNDS[level])
    except Exception:
        mac_alert(text, title, _ALERT_STYLE[level], _SOUNDS[level])


def notify_popup(r) -> None:
    """Sticky colored window, top-right, stays until the user clicks OK."""
    title, sub, body = format_result(r)
    _popup(r.level, f"{sub}\n{body}", title)


FAILURE_TITLE = "🔴 Cibus · Check failed"


def notify_failure(text: str, sticky: bool = True) -> None:
    """The daily check could not read the balance. Say so, or the user just stops getting warnings."""
    if sticky:
        _popup("critical", text, FAILURE_TITLE)
    else:
        mac_notify(text, FAILURE_TITLE, _SOUNDS["critical"])


# ---- custom top-right popup (JXA/AppKit, no extra deps) ----
_POPUP_JS = r"""
ObjC.import('AppKit');
ObjC.registerSubclass({
  name: 'CibusHandler',
  methods: { 'clicked:': { types: ['void', ['id']], implementation: function(s) { $.NSApp.stopModal; } } }
});
function run(argv) {
  var title = argv[0], text = argv[1];
  var r = parseFloat(argv[2]), g = parseFloat(argv[3]), b = parseFloat(argv[4]), dark = argv[5] === '1';
  var app = $.NSApplication.sharedApplication;
  app.setActivationPolicy($.NSApplicationActivationPolicyAccessory);
  app.setAppearance($.NSAppearance.appearanceNamed($.NSAppearanceNameAqua));  // dark text must stay dark in dark mode
  var vf = $.NSScreen.mainScreen.visibleFrame;
  var W = 380, H = 150, M = 16;
  var rect = $.NSMakeRect(vf.origin.x + vf.size.width - W - M, vf.origin.y + vf.size.height - H - M, W, H);
  var win = $.NSWindow.alloc.initWithContentRectStyleMaskBackingDefer(rect, $.NSWindowStyleMaskBorderless, $.NSBackingStoreBuffered, false);
  win.setLevel(25);
  win.setBackgroundColor($.NSColor.colorWithSRGBRedGreenBlueAlpha(r, g, b, 1));
  win.setOpaque(true);
  win.setHasShadow(true);
  var cv = win.contentView;
  cv.setWantsLayer(true);
  cv.layer.setCornerRadius(12);
  var fg = dark ? $.NSColor.colorWithSRGBRedGreenBlueAlpha(0.13, 0.11, 0.10, 1) : $.NSColor.whiteColor;
  var t = $.NSTextField.labelWithString(title);
  t.setFont($.NSFont.boldSystemFontOfSize(15)); t.setTextColor(fg);
  t.setFrame($.NSMakeRect(16, H - 38, W - 32, 22));
  var m = $.NSTextField.wrappingLabelWithString(text);
  m.setFont($.NSFont.systemFontOfSize(13)); m.setTextColor(fg);
  m.setFrame($.NSMakeRect(16, 50, W - 32, H - 96));
  var h = $.CibusHandler.alloc.init;
  var btn = $.NSButton.buttonWithTitleTargetAction('', h, 'clicked:');
  btn.setFrame($.NSMakeRect(W - 96, 12, 80, 30));
  var box = $.NSBox.alloc.initWithFrame($.NSMakeRect(W - 96, 12, 80, 30));  // white pill behind OK
  box.setBoxType(4); box.setTitlePosition(0); box.setBorderWidth(0); box.setCornerRadius(7);
  box.setFillColor($.NSColor.colorWithSRGBRedGreenBlueAlpha(1, 1, 1, 0.85));
  btn.setBordered(false);
  var ok = $.NSTextField.labelWithString('OK');  // own label: borderless buttons draw a dimmed title
  ok.setFont($.NSFont.systemFontOfSize(13)); ok.setTextColor($.NSColor.blackColor); ok.setAlignment(1);
  ok.setFrame($.NSMakeRect(W - 96, 18, 80, 18));
  btn.setKeyEquivalent('\r');
  cv.addSubview(t); cv.addSubview(m); cv.addSubview(box); cv.addSubview(ok); cv.addSubview(btn);
  win.makeKeyAndOrderFront(null);
  app.runModalForWindow(win);
}
"""

# level -> (r, g, b, dark text)
_COLORS = {
    "info": (0.74, 0.85, 0.76, True),     # soft sage (dark text)
    "notice": (0.96, 0.87, 0.62, True),   # soft sand (dark text)
    "warning": (0.96, 0.75, 0.55, True),   # soft peach (dark text)
    "critical": (0.93, 0.62, 0.59, True),   # soft coral (dark text)
}


def mac_popup(level: str, text: str, title: str, sound: str | None = None) -> None:
    if sound:
        subprocess.Popen(["afplay", f"/System/Library/Sounds/{sound}.aiff"])
    r, g, b, dark = _COLORS[level]
    proc = subprocess.Popen(["osascript", "-l", "JavaScript", "-e", _POPUP_JS, title, text,
                             str(r), str(g), str(b), "1" if dark else "0"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _track(proc)

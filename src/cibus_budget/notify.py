"""Post a short message to a Teams Workflows webhook (Adaptive Card payload)."""
from __future__ import annotations

import json
import urllib.request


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


def mac_notify(text: str, title: str = "Cibus budget", sound: str | None = None) -> None:
    """Native macOS notification. Text passed as argv (no shell/AppleScript injection)."""
    import subprocess

    subprocess.run(
        ["osascript",
         "-e", "on run argv",
         "-e", "display notification (item 1 of argv) with title (item 2 of argv)"
               + (" sound name (item 3 of argv)" if sound else ""),
         "-e", "end run", text, title, *([sound] if sound else [])],
        check=True, timeout=30)


# level -> (emoji color, title, alert style, sound, sticky)
STYLE = {
    "ok":     ("🟢", "Cibus budget: OK", "informational", None, True),
    "light":  ("🟡", "Cibus: light warning", "informational", "Ping", True),
    "strong": ("🟠", "Cibus: STRONG warning", "warning", "Sosumi", True),
    "danger": ("🔴", "Cibus: DANGER - spend your money!", "critical", "Basso", True),
}


def mac_alert(text: str, title: str, style: str, sound: str | None = None) -> None:
    """Sticky dialog: stays on screen until user clicks OK (macOS can't color it; emoji+icon used)."""
    import subprocess

    if sound:
        subprocess.Popen(["afplay", f"/System/Library/Sounds/{sound}.aiff"])
    subprocess.run(
        ["osascript",
         "-e", "on run argv",
         "-e", f'display alert (item 1 of argv) message (item 2 of argv) as {style} '
               'buttons {"OK"} default button "OK"',
         "-e", "end run", title, text],
        check=True, capture_output=True)  # no timeout: waits for click


def notify_mac(level: str, text: str) -> None:
    emoji, title, style, sound, sticky = STYLE[level]
    if sticky:
        try:
            mac_popup(level, text, f"{emoji} {title}", sound)
        except Exception:  # fall back to centered native dialog
            mac_alert(text, f"{emoji} {title}", style, sound)
    else:
        mac_notify(text, f"{emoji} {title}")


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
  var fg = dark ? $.NSColor.blackColor : $.NSColor.whiteColor;
  var t = $.NSTextField.labelWithString(title);
  t.setFont($.NSFont.boldSystemFontOfSize(15)); t.setTextColor(fg);
  t.setFrame($.NSMakeRect(16, H - 38, W - 32, 22));
  var m = $.NSTextField.wrappingLabelWithString(text);
  m.setFont($.NSFont.systemFontOfSize(13)); m.setTextColor(fg);
  m.setFrame($.NSMakeRect(16, 50, W - 32, H - 96));
  var h = $.CibusHandler.alloc.init;
  var btn = $.NSButton.buttonWithTitleTargetAction('OK', h, 'clicked:');
  btn.setFrame($.NSMakeRect(W - 96, 12, 80, 30));
  btn.setKeyEquivalent('\r');
  cv.addSubview(t); cv.addSubview(m); cv.addSubview(btn);
  win.makeKeyAndOrderFront(null);
  app.runModalForWindow(win);
}
"""

# level -> (r, g, b, dark text)
_COLORS = {
    "ok": (0.18, 0.62, 0.35, False),
    "light": (0.98, 0.80, 0.20, True),
    "strong": (0.95, 0.50, 0.10, False),
    "danger": (0.82, 0.12, 0.12, False),
}


def mac_popup(level: str, text: str, title: str, sound: str | None = None) -> None:
    import subprocess

    if sound:
        subprocess.Popen(["afplay", f"/System/Library/Sounds/{sound}.aiff"])
    r, g, b, dark = _COLORS[level]
    subprocess.run(["osascript", "-l", "JavaScript", "-e", _POPUP_JS, title, text,
                    str(r), str(g), str(b), "1" if dark else "0"],
                   check=True, capture_output=True)  # waits for click

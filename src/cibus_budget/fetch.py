"""Login once in a visible browser (you type creds + OTP). Token cookie is saved,
then balance is fetched via plain HTTP -- no browser needed on later runs."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

WEB = "https://consumers.pluxee.co.il"
API = os.getenv("CIBUS_API", "https://api.consumers.pluxee.co.il")
from . import config

TOKEN_FILE = Path(os.getenv("CIBUS_TOKEN_FILE", config.HOME / "token"))
LOGIN_TIMEOUT = 300


def login() -> None:
    from playwright.sync_api import sync_playwright

    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    profile = TOKEN_FILE.parent / "browser-profile"
    with sync_playwright() as p:
        kw = dict(headless=False, args=["--disable-blink-features=AutomationControlled"],
                  ignore_default_args=["--enable-automation"])
        try:  # prefer real Chrome: less likely to be flagged as a bot
            ctx = p.chromium.launch_persistent_context(str(profile), channel="chrome", **kw)
        except Exception:
            print("real Chrome not found, using bundled Chromium")
            ctx = p.chromium.launch_persistent_context(str(profile), **kw)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(WEB)
        print("Log in in the browser (incl. OTP). Waiting for token...")
        deadline, token = time.time() + LOGIN_TIMEOUT, None
        while time.time() < deadline and not token:
            token = next(({"cookie": c["name"], "value": c["value"]} for c in ctx.cookies()
                          if c["name"].startswith("token") and c["value"]), None)
            time.sleep(1)
        ctx.close()
    if not token:
        raise SystemExit("no token cookie seen; login didn't complete")
    TOKEN_FILE.write_text(json.dumps(token))
    TOKEN_FILE.chmod(0o600)
    print(f"token saved: {TOKEN_FILE}")


def _load_env() -> None:
    config.bootstrap()


def _auto_login(debug: bool = False) -> bool:
    """Headless login with CIBUS_USER/CIBUS_PASS using the saved profile (device cookie may skip OTP).
    Returns False if OTP/extra step needed."""
    from playwright.sync_api import sync_playwright

    _load_env()
    user, pw = os.getenv("CIBUS_USER"), os.getenv("CIBUS_PASS")
    if user and not pw:
        pw = config.keychain_get(user)
    if not (user and pw):
        return False
    profile = TOKEN_FILE.parent / "browser-profile"
    profile.mkdir(parents=True, exist_ok=True)
    t = None
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(profile), channel="chrome", headless=True,
            args=["--disable-blink-features=AutomationControlled"])
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(WEB + "/login", wait_until="domcontentloaded")
        page.wait_for_timeout(3000)
        if "/login" in page.url:
            page.wait_for_selector("#user", timeout=15000)
            page.fill("#user", user)
            page.fill("#password", pw)
            box = page.locator("#remember-me-checkbox")
            if not box.is_checked():
                page.locator("label[for=remember-me-checkbox]").click()
            page.get_by_role("button", name="כניסה").click()
        deadline = time.time() + 30
        while time.time() < deadline and not t:
            t = next(({"cookie": c["name"], "value": c["value"]} for c in ctx.cookies()
                      if c["name"].startswith("token") and c["value"]), None)
            time.sleep(1)
        if not t and debug:
            Path("debug").mkdir(exist_ok=True)
            page.screenshot(path="debug/login_fail.png")
            print("login failed, url:", page.url)
        ctx.close()
    if not t:
        return False
    TOKEN_FILE.write_text(json.dumps(t))
    TOKEN_FILE.chmod(0o600)
    return True


def auto_login(debug: bool = False) -> bool:
    try:
        return _auto_login(debug)
    except Exception as e:  # network, wrong page, Chrome missing... -> one clean line
        print(f"auto-login failed: {type(e).__name__}: {str(e).splitlines()[0][:120]}")
        return False


def _call(t: dict) -> dict:
    app_id = t["cookie"].split("_", 1)[1].upper()  # token_<app-id>
    req = urllib.request.Request(
        f"{API}/api/prx_user_info.py?version=0",
        headers={"cookie": f"token={t['value']}", "application-id": app_id,
                 "accept": "application/json, text/plain, */*",
                 "origin": WEB, "referer": WEB + "/", "user-agent": "Mozilla/5.0"},
    )
    return json.load(urllib.request.urlopen(req, timeout=30))


def fetch_balance(debug: bool = False) -> float:
    if not TOKEN_FILE.exists() and not auto_login():
        raise SystemExit("no session. run: cibus-budget login")
    try:
        info = _call(json.loads(TOKEN_FILE.read_text()))
    except urllib.error.HTTPError as e:
        if e.code not in (400, 401, 403):
            raise
        info = {}
    if info.get("budget_balance") is None:  # expired/invalid -> silent refresh, retry once
        if not auto_login():
            raise SystemExit("login failed or OTP needed. Check: cibus-budget config show ; then run: cibus-budget login")
        try:
            info = _call(json.loads(TOKEN_FILE.read_text()))
        except urllib.error.HTTPError:
            info = {}
    if debug:
        print({k: info.get(k) for k in ("budget", "budget_balance", "cycle")})
    if info.get("budget_balance") is None:
        raise SystemExit("login failed or OTP needed. Check: cibus-budget config show ; then run: cibus-budget login")
    return float(info["budget_balance"])

"""Fetch the Cibus balance. A login (visible, or headless with the saved password) saves the
site token cookie to a file; the balance is then read with plain HTTP, no browser needed."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import config

WEB = "https://consumers.pluxee.co.il"
API = os.getenv("CIBUS_API", "https://api.consumers.pluxee.co.il")
TOKEN_FILE = Path(os.getenv("CIBUS_TOKEN_FILE", config.HOME / "token"))
PROFILE = TOKEN_FILE.parent / "browser-profile"
LOGIN_TIMEOUT = 300
_ARGS = ["--disable-blink-features=AutomationControlled"]


def _launch(p, headless: bool, fallback: bool):
    """Persistent browser context. Real Chrome is less likely to be flagged as a bot;
    bundled Chromium is only a fallback (visible login only)."""
    PROFILE.mkdir(parents=True, exist_ok=True)
    kw = dict(headless=headless, args=_ARGS, ignore_default_args=["--enable-automation"])
    try:
        return p.chromium.launch_persistent_context(str(PROFILE), channel="chrome", **kw)
    except Exception:
        if not fallback:
            raise
        print("real Chrome not found, using bundled Chromium")
        return p.chromium.launch_persistent_context(str(PROFILE), **kw)


def _wait_token(ctx, timeout: float) -> dict | None:
    """Poll the browser cookies until the site's token cookie shows up."""
    deadline = time.time() + timeout
    while True:
        t = next(({"cookie": c["name"], "value": c["value"]} for c in ctx.cookies()
                  if c["name"].startswith("token") and c["value"]), None)
        if t or time.time() >= deadline:
            return t
        time.sleep(1)


def _save_token(t: dict) -> None:
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(json.dumps(t))
    TOKEN_FILE.chmod(0o600)


def login() -> None:
    """Visible login: you type credentials and the OTP, the token is saved."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        ctx = _launch(p, headless=False, fallback=True)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(WEB)
        print("Log in in the browser (incl. OTP). Waiting for token...")
        token = _wait_token(ctx, LOGIN_TIMEOUT)
        ctx.close()
    if not token:
        raise SystemExit("no token cookie seen; login didn't complete")
    _save_token(token)
    print(f"token saved: {TOKEN_FILE}")


def _auto_login(debug: bool = False) -> bool:
    """Headless login with the stored username/password and the saved profile (device cookie may
    skip OTP). Returns False if OTP or an extra step is needed."""
    from playwright.sync_api import sync_playwright

    config.bootstrap()
    user, pw = os.getenv("CIBUS_USER"), os.getenv("CIBUS_PASS")
    if user and not pw:
        pw = config.keychain_get(user)
    if not (user and pw):
        return False
    with sync_playwright() as p:
        ctx = _launch(p, headless=True, fallback=False)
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
        t = _wait_token(ctx, 30)
        if not t and debug:
            Path("debug").mkdir(exist_ok=True)
            page.screenshot(path="debug/login_fail.png")
            print("login failed, url:", page.url)
        ctx.close()
    if not t:
        return False
    _save_token(t)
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


AUTH_CODES = (400, 401, 403)
LOGIN_HINT = "login failed or OTP needed. Check: cibus-budget config show ; then run: cibus-budget login"


class FetchError(SystemExit):
    """Balance could not be read. `kind` is "login" when only a fresh login can fix it."""

    def __init__(self, msg: str, kind: str = "other"):
        super().__init__(msg)
        self.kind = kind


class Unauthorized(Exception):
    """Token missing, expired or rejected: a fresh login can fix it."""


class Transient(Exception):
    """No network, timeout or a server hiccup: trying again later may work. Message = final error text."""


# Seconds to wait between tries when retrying (~2 min total). Covers a laptop that just woke up
# and has no Wi-Fi yet.
RETRY_DELAYS = (5, 15, 30, 60)


def _read_balance(t: dict, debug: bool = False) -> float:
    """Call the API once. Unauthorized -> Unauthorized. Anything else odd -> SystemExit that
    says what is wrong, without a pointless re-login."""
    try:
        info = _call(t)
    except urllib.error.HTTPError as e:
        if e.code in AUTH_CODES:
            raise Unauthorized(f"HTTP {e.code}") from None
        if e.code >= 500 or e.code == 429:
            raise Transient(f"Cibus API error: HTTP {e.code}. Try again later.") from None
        raise FetchError(f"Cibus API error: HTTP {e.code}. Try again later.") from None
    except (OSError, ValueError) as e:  # URLError, timeout, reset; ValueError = non-JSON (captive portal)
        raise Transient(f"Cibus not reachable ({type(e).__name__}). Check your connection.") from None
    if not isinstance(info, dict):
        raise FetchError(f"Cibus API changed: expected a JSON object, got {type(info).__name__}.")
    if debug:
        print({k: info.get(k) for k in ("budget", "budget_balance", "cycle")})
    if info.get("budget_balance") is not None:
        try:
            return float(info["budget_balance"])
        except (TypeError, ValueError):
            raise FetchError(f"Cibus API changed: budget_balance is not a number "
                             f"({type(info['budget_balance']).__name__}).") from None
    if info.get("http_code") in AUTH_CODES:  # API answers 200 with the error in the body
        raise Unauthorized(f"code {info.get('code')}: {info.get('msg')}")
    if "code" in info or "msg" in info:
        raise FetchError(f"Cibus API error: code {info.get('code')}: {info.get('msg')}")
    raise FetchError("Cibus API changed: no 'budget_balance' in the response "
                     f"(fields: {', '.join(sorted(info)) or 'none'}). Not an expired login.")


def fetch_balance(debug: bool = False, retry: bool = False) -> float:
    """Read the balance. Expired login -> one silent re-login. With retry=True (unattended runs),
    network/server errors are retried with backoff (RETRY_DELAYS) before giving up."""
    if not TOKEN_FILE.exists() and not auto_login():
        raise FetchError("no session. run: cibus-budget login", "login")
    delays = list(RETRY_DELAYS) if retry else []
    relogged = False
    while True:
        try:
            return _read_balance(json.loads(TOKEN_FILE.read_text()), debug)
        except Transient as e:
            if not delays:
                raise FetchError(str(e)) from None
            wait = delays.pop(0)
            if debug:
                print(f"{e} retry in {wait}s")
            time.sleep(wait)
        except Unauthorized as e:
            if debug:
                print(f"unauthorized: {e}")
            if relogged or not auto_login():  # expired -> silent refresh, retry once
                raise FetchError(LOGIN_HINT, "login") from None
            relogged = True

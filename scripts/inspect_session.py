"""List cookie names/domains + localStorage keys from the saved login profile. No values printed."""
from pathlib import Path

from playwright.sync_api import sync_playwright

profile = Path.home() / ".cibus-budget-pace" / "browser-profile"
with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(
        str(profile), channel="chrome", headless=True,
        args=["--disable-blink-features=AutomationControlled"])
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto("https://consumers.pluxee.co.il", wait_until="networkidle")
    print("url:", page.url)
    for c in ctx.cookies():
        print("cookie:", c["name"], "|", c["domain"], "| len", len(c["value"]))
    print("localStorage keys:", page.evaluate("Object.keys(localStorage)"))
    print("sessionStorage keys:", page.evaluate("Object.keys(sessionStorage)"))
    ctx.close()

"""Headless dashboard smoke test (B6.12): any console/page error fails; screenshot saved as smoke.png."""
import sys

from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8000/?dev=1"


def main():
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.on("console", lambda m: m.type == "error" and errors.append(f"console: {m.text}"))
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("dialog", lambda d: d.accept())
        page.goto(URL)
        page.click("#dev-mode-sim")
        page.click('.dev-scenario[data-scenario="tailgate"]')
        page.wait_for_timeout(6000)
        badge = page.inner_text("#mode-badge").strip()
        picked = page.input_value("#select-mode")
        swipes = page.locator('#timeline li[data-type="badge.swipe"]').count()
        page.screenshot(path="smoke.png")
        browser.close()
    if badge != "SIM":
        errors.append(f"#mode-badge is {badge!r}, expected 'SIM'")
    if picked != "sim":
        errors.append(f"#select-mode is {picked!r}, expected 'sim'")
    if not swipes:
        errors.append('no #timeline li[data-type="badge.swipe"]')
    for e in errors:
        print("FAIL", e)
    if not errors:
        print(f"OK dashboard smoke: mode SIM, {swipes} badge.swipe in timeline, no console errors")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())

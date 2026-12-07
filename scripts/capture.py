"""Capture the seeded console from a running loopback server."""

import argparse
import os
from pathlib import Path
from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default="demo")
    parser.add_argument("--output", type=Path, default=Path("docs/screenshots"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROME_PATH"))
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 1040}, device_scale_factor=1)
            page.goto(args.url)
            page.get_by_label("Username").fill(args.username)
            page.get_by_label("Password", exact=True).fill(os.environ["AGENTLENS_DEMO_PASSWORD"])
            page.get_by_role("button", name="Sign in", exact=True).click()
            expect(page.get_by_role("heading", name="Recent executions")).to_be_visible()
            page.screenshot(path=args.output / "overview.png")
            page.get_by_role("link", name="Traces", exact=True).click()
            page.get_by_label("Status", exact=True).select_option("error")
            page.locator("tbody tr a").first.click()
            expect(page.get_by_role("heading", name="Execution waterfall")).to_be_visible()
            page.screenshot(path=args.output / "waterfall.png")
            page.get_by_role("link", name="Overview", exact=True).click()
            page.set_viewport_size({"width": 390, "height": 844})
            expect(page.get_by_role("heading", name="Recent executions")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.screenshot(path=args.output / "mobile.png")
        finally:
            browser.close()


if __name__ == "__main__":
    main()

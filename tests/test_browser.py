from concurrent.futures import ThreadPoolExecutor
import os
from django.test import LiveServerTestCase
from playwright.sync_api import expect, sync_playwright

from agentlens import AgentLens
from lab.alerts import check_alerts
from lab.evaluations import process_one


class BrowserWorkflow(LiveServerTestCase):
    def test_operator_workflow(self):
        with sync_playwright() as pw:
            options = {"headless": True}
            if os.getenv("CHROME_PATH"):
                options["executable_path"] = os.environ["CHROME_PATH"]
            browser = pw.chromium.launch(**options)
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 1050})
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(self.live_server_url)
                page.get_by_role("button", name="Register", exact=True).click()
                page.get_by_label("Username").fill("operator")
                page.get_by_label("Password", exact=True).fill("browser-test-password")
                page.get_by_role("button", name="Create account").click()
                expect(page.get_by_role("heading", name="Overview", exact=True)).to_be_visible()

                def nav(name):
                    page.get_by_role("link", name=name, exact=True).click()

                nav("Settings")
                page.get_by_role("button", name="Create project").click()
                page.get_by_label("Project name").fill("Browser project")
                page.get_by_role("button", name="Save", exact=True).click()
                expect(page.locator('select[aria-label="Project"] option:checked')).to_have_text(
                    "Browser project"
                )
                page.get_by_role("button", name="Generate API key").click()
                key = page.locator("dialog pre").inner_text()
                page.get_by_role("button", name="Close").click()
                sdk = AgentLens(key, self.live_server_url, batch_size=1)
                with sdk.trace("Browser trace", session="conversation"):
                    with sdk.span("root", "agent"):
                        with sdk.span("lookup", "tool"):
                            pass
                self.assertTrue(sdk.shutdown())
                nav("Traces")
                page.get_by_role("link", name="Browser trace").click()
                expect(page.get_by_role("heading", name="Execution waterfall")).to_be_visible()
                page.get_by_role("button", name="lookup").click()
                expect(page.locator("dialog pre")).to_contain_text('"kind": "tool"')
                page.get_by_role("button", name="Close").click()
                nav("Datasets")
                page.get_by_role("button", name="Create dataset").click()
                page.get_by_label("Dataset name").fill("Routing")
                page.get_by_role("button", name="Save revision").click()
                expect(page.get_by_role("heading", name="Routing")).to_be_visible()
                nav("Evaluations")
                for target in ("baseline", "candidate"):
                    page.get_by_role("button", name="Queue evaluation").click()
                    page.get_by_label("Recorded target").fill(target)
                    page.get_by_role("button", name="Queue run").click()
                    expect(page.locator("dialog")).to_have_count(0)
                    with ThreadPoolExecutor(1) as workers:
                        self.assertTrue(workers.submit(process_one).result())
                nav("Experiments")
                page.get_by_role("button", name="Compare runs").click()
                expect(page.get_by_text("New failure", exact=True)).to_be_visible()
                nav("Alerts")
                page.get_by_role("button", name="Create rule").click()
                page.get_by_label("Metric", exact=True).select_option("score_drop")
                page.get_by_label("Threshold", exact=True).fill("0.1")
                page.get_by_role("button", name="Save", exact=True).click()
                expect(page.locator("dialog")).to_have_count(0)
                with ThreadPoolExecutor(1) as workers:
                    workers.submit(check_alerts).result()
                page.get_by_role("button", name="Refresh").click()
                page.get_by_role("button", name="Acknowledge").click()
                expect(page.get_by_text("Acknowledged", exact=True)).to_be_visible()
                nav("Traces")
                page.get_by_label("Status", exact=True).select_option("error")
                expect(page.get_by_text("No records in this view.")).to_be_visible()
                page.get_by_role("button", name="Sign out").click()
                page.get_by_label("Username").fill("operator")
                page.get_by_label("Password", exact=True).fill("browser-test-password")
                page.get_by_role("button", name="Sign in", exact=True).click()
                expect(page.get_by_role("heading", name="Trace explorer")).to_be_visible()
                page.set_viewport_size({"width": 390, "height": 844})
                page.get_by_role("button", name="Menu").click()
                nav("Overview")
                expect(page.get_by_role("heading", name="Recent executions")).to_be_visible()
                self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                self.assertEqual(errors, [])
            finally:
                browser.close()

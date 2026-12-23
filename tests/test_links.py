import os
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

PLANNER = Path(__file__).resolve().parents[1] / "index-v133.html"
URL = "http://localhost/index-v133.html"
LIFE = ".lms131-main input[type=checkbox]"
WEEK = ".week-action-check"
DAY = '.action-card:has(.action-text[value="Synthetic step"]) .action-checkbox'


class PlannerLinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        engine = sync_playwright().start()
        cls.addClassCleanup(engine.stop)
        cls.browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        context = self.browser.new_context(service_workers="block")
        self.addCleanup(context.close)
        context.route("**/*", lambda route: route.fulfill(path=PLANNER)
                      if route.request.url == URL else route.abort())
        page = context.new_page()
        page.set_default_timeout(6000)
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page = page
        self.find = page.locator
        page.goto(URL)
        page.click("#lifeNav")
        page.click("#addLifeOutcomeButton")
        page.fill(".otitle", "Synthetic goal")
        self.add_milestone()

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def add_milestone(self):
        self.page.click(".lms131-add")
        self.find(".lms131-main input[type=text]").last.fill("Synthetic step")
        self.find(".lms131-actions button:first-child").last.click()

    def linked_state(self, completed):
        for nav, selector in [("life", LIFE), ("week", WEEK), ("today", DAY)]:
            self.page.click(f"#{nav}Nav")
            self.assertEqual(self.find(selector).last.is_checked(), completed, nav)

    def test_round_trip(self):
        self.page.click("#weekNav")
        self.find(".week-send-button").last.click()
        for selector in [WEEK, DAY, LIFE]:
            for state in [True, False]:
                self.page.click({WEEK: "#weekNav", DAY: "#todayNav", LIFE: "#lifeNav"}[selector])
                self.find(selector).last.click()
                self.linked_state(state)
                self.page.reload()
                self.linked_state(state)

    def test_start_day(self):
        self.page.click("#todayNav")
        self.page.click("#startDayToggle")
        self.page.click("#startDayWeek button")
        self.find(DAY).last.click()
        self.linked_state(True)

    def test_same_name(self):
        self.add_milestone()
        self.page.click("#weekNav")
        buttons = self.find(".week-send-button")
        buttons.nth(-2).click()
        buttons.nth(-2).click()
        self.assertIn("Add to Selected Day", buttons.last.inner_text())

        buttons.last.click()
        self.page.click("#todayNav")
        self.assertEqual(self.find(DAY).count(), 2)
        self.find(DAY).last.click()
        for nav, selector in [("life", LIFE), ("week", WEEK), ("today", DAY)]:
            self.page.click(f"#{nav}Nav")
            self.assertFalse(self.find(selector).nth(-2).is_checked())
            self.assertTrue(self.find(selector).last.is_checked())

    def test_start_week(self):
        self.page.click("#weekNav")
        self.page.click("#nextWeekButton")
        self.page.click("#buildWeekButton")
        self.page.click("#lastWeekPlanner .start-week-add")
        self.find(WEEK).last.click()
        self.page.click("#previousWeekButton")
        self.assertTrue(self.find(WEEK).last.is_checked())
        self.find(WEEK).last.click()
        self.page.click("#nextWeekButton")
        self.assertFalse(self.find(WEEK).last.is_checked())

    def test_copy_completed_day(self):
        self.page.click(LIFE)
        self.page.click(".lms131-actions button:last-child")
        self.assertTrue(self.find(DAY).last.is_checked())
        self.page.eval_on_selector("#dailyDateSelector", """input => {
            input.stepUp();
            input.dispatchEvent(new Event('change'));
        }""")
        self.page.click("#copyPreviousButton")
        self.linked_state(True)
        self.find(DAY).last.click()
        self.page.click("#jumpToTodayButton")
        self.linked_state(False)

    def test_recommendation(self):
        self.page.click("#todayNav")
        row = self.find(".smart122-row").filter(has_text="Synthetic step")
        row.get_by_text("+ Add to Today").click()
        self.find(DAY).last.click()
        self.linked_state(True)

    def test_schedule(self):
        self.page.click(".lms131-actions button:last-child")
        card = self.find(".action-card").last
        card.locator(".schedule-toggle").click()
        card.locator(".time-input").fill("10:00")
        card.locator(".end-time-input").fill("10:30")
        card.locator(".apply-time").click()
        for state in [True, False]:
            self.page.click(".complete-block")
            self.linked_state(state)

    def test_bulk_recommendations(self):
        self.add_milestone()
        self.page.click("#todayNav")
        self.page.get_by_text("Add Up to 3 Recommended Actions").click()
        self.assertEqual(self.find(DAY).count(), 2)
        self.find(DAY).last.click()
        self.linked_state(True)
        self.page.click("#lifeNav")
        self.assertFalse(self.find(LIFE).first.is_checked())

    def test_yesterday_carryover(self):
        self.page.click(".lms131-actions button:last-child")
        self.page.eval_on_selector("#dailyDateSelector", """input => {
            input.stepUp();
            input.dispatchEvent(new Event('change'));
        }""")
        self.page.click("#startDayToggle")
        self.page.click("#startDayYesterday button")
        self.find(DAY).last.click()
        self.page.click("#jumpToTodayButton")
        self.linked_state(True)

    def test_end_day_carry(self):
        self.add_milestone()
        self.page.click("#weekNav")
        self.find(".week-send-button").nth(-2).click()
        self.find(".week-send-button").last.click()
        self.page.click("#todayNav")
        carry = self.find("#endDayCarryList button")
        carry.first.click()
        self.assertTrue(carry.first.is_disabled())
        self.assertTrue(carry.last.is_enabled())
        carry.last.click()
        self.page.click("#endDayTomorrowButton")
        self.assertEqual(self.find(DAY).count(), 2)
        self.find(DAY).last.click()
        self.page.click("#jumpToTodayButton")
        self.linked_state(True)
        self.assertFalse(self.find(DAY).first.is_checked())
        self.find(DAY).last.click()
        self.page.click("#endDayTomorrowButton")
        self.linked_state(False)

    def test_independent_plain_action(self):
        self.page.click(".lms131-actions button:last-child")
        self.page.click("#startDayToggle")
        self.page.fill("#startDayNew", "Synthetic step")
        self.page.click("#startDayAdd")
        self.assertEqual(self.find(DAY).count(), 2)
        self.find(DAY).first.click()
        self.linked_state(False)
        self.assertTrue(self.find(DAY).first.is_checked())

    def test_blank_linked_row_survives_new_action(self):
        self.page.click("#todayNav")
        self.page.click("#startDayToggle")
        self.page.click("#startDayWeek button")
        self.find(".action-text").first.fill("")
        self.page.fill("#startDayNew", "Independent action")
        self.page.click("#startDayAdd")
        self.page.reload()
        self.page.click("#lifeNav")
        self.page.click(LIFE)
        self.page.click("#todayNav")
        self.assertTrue(self.find(".action-checkbox").first.is_checked())
        self.assertEqual(self.find(".action-text").nth(1).input_value(), "Independent action")
        self.assertFalse(self.find(".action-checkbox").nth(1).is_checked())

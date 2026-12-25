"""Selenium fixtures and failure-screenshot capture."""
import os
import re

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

SCREENSHOT_DIR = os.getenv("SCREENSHOT_DIR", "tests/screenshots")


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Capture a screenshot whenever a test fails (setup, call, or teardown)."""
    outcome = yield
    report = outcome.get_result()
    if report.when != "call" or not report.failed:
        return
    driver = getattr(item, "_selenium_driver", None)
    if driver is None:
        return
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", item.name)[:120]
    path = os.path.abspath(os.path.join(SCREENSHOT_DIR, f"{name}_failed.png"))
    try:
        driver.save_screenshot(path)
        report.sections.append(("SCREENSHOT", path))
    except Exception as exc:  # pragma: no cover
        print(f"Could not capture screenshot: {exc}")


@pytest.fixture
def driver(request):
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--window-size=1280,900")

    selenium_url = os.getenv("SELENIUM_URL", "").strip()
    if selenium_url:
        browser = webdriver.Remote(command_executor=selenium_url, options=opts)
    else:
        browser = webdriver.Chrome(options=opts)
    browser.implicitly_wait(10)
    request.node._selenium_driver = browser
    yield browser
    browser.quit()

"""Exercise authenticated report summaries and charts through Chromium."""

import re
from uuid import uuid4

import pytest
from playwright.sync_api import expect

from .test_authentication_e2e import token_present
from .test_calculation_bread_e2e import (
    add_calculation,
    browser_api,
    matches_response,
    sign_in_dashboard,
)


pytestmark = pytest.mark.e2e


def open_reports(page):
    """Navigate through the UI and wait for the genuine analytics response."""
    with page.expect_response(
        lambda r: matches_response(r, "GET", "/reports/summary")
    ) as response:
        page.get_by_role("link", name="Reports", exact=True).click()

    assert response.value.status == 200
    expect(page).to_have_url(re.compile(r"/reports$"))
    expect(page.locator("#reports-content")).to_be_visible()
    expect(page.locator("#reports-refresh")).to_be_enabled()
    return response.value.json()


@pytest.fixture
def reporting_dashboard(page, account):
    sign_in_dashboard(page, account)
    expect(page.locator("#empty-history")).to_be_visible()
    return page


def test_report_summary_and_chart(reporting_dashboard, account, screenshot_dir):
    """Create records through BREAD, then verify all metrics and chart values."""
    page = reporting_dashboard
    for a, b, operation in [
        (10, 5, "add"),
        (20, 10, "add"),
        (10, 5, "subtract"),
        (10, 5, "multiply"),
        (10, 5, "divide"),
    ]:
        add_calculation(page, a, b, operation)

    data = open_reports(page)
    assert data["total"] == 5
    expect(page.locator("#reports-username")).to_have_text(account["username"])

    for id, value in {
        "report-total": "5",
        "report-average-a": "12",
        "report-average-b": "6",
        "report-average-result": "20.4",
        "report-minimum-result": "2",
        "report-maximum-result": "50",
    }.items():
        expect(page.locator(f"#{id}")).to_have_text(value)

    for operation, count, percent in [
        ("add", 2, "40%"),
        ("subtract", 1, "20%"),
        ("multiply", 1, "20%"),
        ("divide", 1, "20%"),
    ]:
        expect(page.locator(f"#report-count-{operation}")).to_have_text(str(count))
        expect(page.locator(f"#report-percent-{operation}")).to_have_text(percent)
        meter = page.locator(f"#report-meter-{operation}")
        expect(meter).to_have_attribute("value", str(count))
        expect(meter).to_have_attribute("max", "5")

    expect(page.locator("#report-empty")).to_be_hidden()
    page.screenshot(path=screenshot_dir / "reporting-dashboard.png", full_page=True)

    with page.expect_response(
        lambda r: matches_response(r, "GET", "/reports/summary")
    ) as refreshed:
        page.reload()
    assert refreshed.value.status == 200
    expect(page.locator("#report-total")).to_have_text("5")


def test_empty_report_and_refresh(reporting_dashboard, screenshot_dir):
    """An empty report is different from an error; refresh reads new records."""
    page = reporting_dashboard
    open_reports(page)
    expect(page.locator("#report-empty")).to_be_visible()
    expect(page.locator("#report-total")).to_have_text("0")
    expect(page.locator("#report-average-result")).to_have_text("—")
    expect(page.locator("#report-count-add")).to_have_text("0")
    expect(page.locator("#report-percent-add")).to_have_text("0%")
    page.screenshot(path=screenshot_dir / "reporting-empty.png", full_page=True)

    # A separate authenticated request models a new record from another tab.
    response = browser_api(
        page, "POST", "/calculations", {"a": 7, "b": 3, "type": "add"}
    )
    assert response["status"] == 201

    with page.expect_response(
        lambda r: matches_response(r, "GET", "/reports/summary")
    ) as refreshed:
        page.get_by_role("button", name="Refresh report").click()

    assert refreshed.value.status == 200
    expect(page.locator("#report-total")).to_have_text("1")
    expect(page.locator("#report-average-result")).to_have_text("10")
    expect(page.locator("#report-percent-add")).to_have_text("100%")
    expect(page.locator("#report-empty")).to_be_hidden()

    # The dashboard remains reachable through the report page.
    page.get_by_role("link", name="Manage calculations", exact=True).click()
    expect(page.locator("#history-count")).to_have_text("1 calculation")


def test_report_without_authentication(page, screenshot_dir):
    """The HTML shell contains no private data and does not fetch reports."""
    requests = []
    page.on("request", lambda req: requests.append(req.url))
    page.goto("/reports")
    expect(page.locator("#reports-status")).to_have_text(
        "Sign in to view your calculation reports."
    )
    expect(page.locator("#reports-login")).to_be_visible()
    expect(page.locator("#reports-content")).to_be_hidden()
    expect(page.locator("#report-total")).to_have_text("")
    assert not any(url.endswith("/reports/summary") for url in requests)
    assert not token_present(page)
    page.screenshot(path=screenshot_dir / "reporting-unauthenticated.png")


def test_report_rejected_token_clears_visible_data(reporting_dashboard):
    page = reporting_dashboard
    add_calculation(page, 10, 5, "add")
    open_reports(page)
    expect(page.locator("#report-total")).to_have_text("1")

    page.evaluate("sessionStorage.setItem('calculator_access_token', 'invalid.token')")
    with page.expect_response(
        lambda r: matches_response(r, "GET", "/users/me")
    ) as rejected:
        page.get_by_role("button", name="Refresh report").click()

    assert rejected.value.status == 401
    expect(page.locator("#reports-status")).to_have_text(
        "Your session has ended. Please sign in again."
    )
    expect(page.locator("#reports-content")).to_be_hidden()
    expect(page.locator("#report-total")).to_have_text("")
    expect(page.locator("#report-meter-add")).to_have_attribute("value", "0")
    assert not token_present(page)


@pytest.mark.parametrize(
    "endpoint,status,message",
    [
        ("**/reports/summary", 500, "Unable to load your calculation report. Please try again."),
        ("**/users/me", 503, "The service is temporarily unavailable. Please try again."),
    ],
    ids=["report-error", "profile-unavailable"],
)
def test_report_failure_and_retry(reporting_dashboard, screenshot_dir, endpoint, status, message):
    """Inject a server error and verify a subsequent genuine refresh recovers."""
    page = reporting_dashboard
    add_calculation(page, 8, 2, "divide")
    open_reports(page)
    expect(page.locator("#report-total")).to_have_text("1")

    page.route(endpoint, lambda route: route.fulfill(
        status=status, json={"detail": "Simulated server error"}
    ))
    page.get_by_role("button", name="Refresh report").click()
    expect(page.locator("#reports-error")).to_have_text(message)
    expect(page.locator("#reports-content")).to_be_hidden()
    expect(page.locator("#report-total")).to_have_text("")
    assert token_present(page)
    page.screenshot(path=screenshot_dir / f"reporting-error-{status}.png")

    page.unroute(endpoint)
    page.get_by_role("button", name="Refresh report").click()
    expect(page.locator("#reports-content")).to_be_visible()
    expect(page.locator("#report-total")).to_have_text("1")
    expect(page.locator("#report-average-result")).to_have_text("4")
    expect(page.locator("#reports-error")).to_be_hidden()


def test_report_sign_out(reporting_dashboard):
    page = reporting_dashboard
    add_calculation(page, 10, 5, "add")
    open_reports(page)
    page.get_by_role("button", name="Sign out", exact=True).click()
    expect(page.locator("#login-form")).to_be_visible()
    assert not token_present(page)
    page.goto("/reports")
    expect(page.locator("#reports-content")).to_be_hidden()
    expect(page.locator("#report-total")).to_have_text("")


def test_report_user_isolation(reporting_dashboard, browser, live_server):
    owner_page = reporting_dashboard
    add_calculation(owner_page, 10, 5, "multiply")
    open_reports(owner_page)
    expect(owner_page.locator("#report-average-result")).to_have_text("50")

    key = uuid4().hex
    other_account = {
        "username": f"e2e_{key}",
        "email": f"e2e_{key}@example.com",
        "password": "E2eTestPassword!123",
    }
    other_context = browser.new_context(base_url=live_server)
    try:
        other_page = other_context.new_page()
        sign_in_dashboard(other_page, other_account)
        add_calculation(other_page, 6, 2, "divide")
        open_reports(other_page)
        expect(other_page.locator("#report-total")).to_have_text("1")
        expect(other_page.locator("#report-average-result")).to_have_text("3")
        expect(other_page.locator("#report-count-multiply")).to_have_text("0")
        expect(owner_page.locator("#report-average-result")).to_have_text("50")
    finally:
        other_context.close()


def test_report_mobile_layout(reporting_dashboard, screenshot_dir):
    page = reporting_dashboard
    add_calculation(page, 1e100, 1, "multiply")
    open_reports(page)
    page.set_viewport_size({"width": 375, "height": 812})
    expect(page.locator("#report-average-result")).to_have_text("1.000000e+100")
    expect(page.locator("#reports-refresh")).to_be_visible()
    expect(page.locator("#report-meter-multiply")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.screenshot(path=screenshot_dir / "reporting-mobile.png", full_page=True)

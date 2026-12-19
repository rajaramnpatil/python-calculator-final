"""Verify authenticated history, page navigation and recovery with Playwright."""

from datetime import datetime, timezone
import re
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
from playwright.sync_api import expect

from .test_authentication_e2e import token_present
from .test_calculation_bread_e2e import (
    add_calculation,
    browser_api,
    sign_in_dashboard,
)
from .test_reporting_dashboard_e2e import open_reports


pytestmark = pytest.mark.e2e


@pytest.fixture
def history_dashboard(page, account):
    sign_in_dashboard(page, account)
    expect(page.locator("#empty-history")).to_be_visible()
    return page


def history_response(response, limit, offset):
    url = urlparse(response.url)
    query = parse_qs(url.query)
    return (
        response.request.method == "GET"
        and url.path == "/reports/history"
        and query == {"limit": [str(limit)], "offset": [str(offset)]}
    )


def history_rows(page):
    return page.locator("#report-history-rows tr")


def history_row(page, record_id):
    return page.locator(
        f'#report-history-rows tr[data-calculation-id="{record_id}"]'
    )


def seed_records(page, number):
    """Persist real records through the API to prepare a multi-page fixture."""
    records = []
    for a in range(1, number + 1):
        response = browser_api(
            page, "POST", "/calculations", {"a": a, "b": 2, "type": "add"}
        )
        assert response["status"] == 201
        records.append(response["data"])
    return records


def select_page_size(page, size):
    with page.expect_response(
        lambda r: history_response(r, size, 0)
    ) as response:
        page.get_by_label("Rows per page", exact=True).select_option(str(size))
    assert response.value.status == 200
    expect(page.locator("#report-page-size")).to_be_enabled()
    return response.value.json()


def click_page(page, direction, limit, offset):
    with page.expect_response(
        lambda r: history_response(r, limit, offset)
    ) as response:
        page.get_by_role("button", name=direction, exact=True).click()
    assert response.value.status == 200
    expect(page.locator("#report-page-size")).to_be_enabled()
    return response.value.json()


def test_history_details_and_newest_first(history_dashboard, screenshot_dir):
    """Verify actual persisted values, operation labels and UTC timestamps."""
    page = history_dashboard
    first = add_calculation(page, 10, 3, "multiply")
    second = add_calculation(page, 9, 2, "divide")
    third = add_calculation(page, -5, 2, "subtract")

    open_reports(page)
    expect(history_rows(page)).to_have_count(3)
    assert history_rows(page).evaluate_all(
        "(rows) => rows.map(row => Number(row.dataset.calculationId))"
    ) == [third["id"], second["id"], first["id"]]

    for record, label, a, b, result in [
        (first, "Multiply", "10", "3", "30"),
        (second, "Divide", "9", "2", "4.5"),
        (third, "Subtract", "-5", "2", "-7"),
    ]:
        created = datetime.fromisoformat(record["created_at"]).astimezone(timezone.utc)
        expect(history_row(page, record["id"]).get_by_role("cell")).to_have_text([
            str(record["id"]), label, a, b, result,
            created.strftime("%Y-%m-%d %H:%M:%S"),
        ])

    expect(page.locator("#report-history-count")).to_have_text(
        "Showing 1–3 of 3 calculations"
    )
    expect(page.locator("#report-page-number")).to_have_text("Page 1 of 1")
    expect(page.locator("#report-previous")).to_be_disabled()
    expect(page.locator("#report-next")).to_be_disabled()
    page.screenshot(path=screenshot_dir / "reporting-history.png", full_page=True)


def test_history_pagination_and_page_size(history_dashboard, screenshot_dir):
    page = history_dashboard
    records = seed_records(page, 7)
    open_reports(page)
    expect(page.locator("#report-page-size")).to_have_value("10")
    expect(history_rows(page)).to_have_count(7)

    analytics_requests = []
    page.on("request", lambda req: analytics_requests.append(req.url)
            if urlparse(req.url).path == "/reports/summary" else None)

    first_page = select_page_size(page, 5)
    assert first_page["total"] == 7
    assert [r["id"] for r in first_page["items"]] == [
        record["id"] for record in reversed(records[2:])
    ]
    expect(history_rows(page)).to_have_count(5)
    expect(page.locator("#report-page-number")).to_have_text("Page 1 of 2")
    expect(page.locator("#report-history-count")).to_have_text("Showing 1–5 of 7 calculations")
    expect(page.locator("#report-previous")).to_be_disabled()
    expect(page.locator("#report-next")).to_be_enabled()
    page.screenshot(path=screenshot_dir / "reporting-history-first-page.png", full_page=True)

    second_page = click_page(page, "Next", 5, 5)
    assert [r["id"] for r in second_page["items"]] == [records[1]["id"], records[0]["id"]]
    expect(history_rows(page)).to_have_count(2)
    expect(page.locator("#report-history-count")).to_have_text("Showing 6–7 of 7 calculations")
    expect(page.locator("#report-page-number")).to_have_text("Page 2 of 2")
    expect(page.locator("#report-next")).to_be_disabled()
    expect(page.locator("#report-previous")).to_be_enabled()
    expect(page.locator("#report-total")).to_have_text("7")
    page.screenshot(path=screenshot_dir / "reporting-history-last-page.png", full_page=True)

    previous = click_page(page, "Previous", 5, 0)
    assert previous == first_page
    expect(history_rows(page)).to_have_count(5)

    select_page_size(page, 20)
    expect(history_rows(page)).to_have_count(7)
    expect(page.locator("#report-page-number")).to_have_text("Page 1 of 1")
    expect(page.locator("#report-next")).to_be_disabled()
    expect(page.locator("#report-total")).to_have_text("7")
    # Paging updates only history, not the aggregate/chart requests.
    assert not analytics_requests


def test_history_recovers_when_last_page_is_deleted(history_dashboard):
    page = history_dashboard
    records = seed_records(page, 6)
    open_reports(page)
    select_page_size(page, 5)
    click_page(page, "Next", 5, 5)
    expect(history_row(page, records[0]["id"])).to_be_visible()

    deleted = browser_api(page, "DELETE", f"/calculations/{records[0]['id']}")
    assert deleted["status"] == 204

    # Refresh attempts the stale offset, then reloads the last available page.
    with page.expect_response(lambda r: history_response(r, 5, 0)) as response:
        page.get_by_role("button", name="Refresh report", exact=True).click()

    assert response.value.status == 200
    expect(page.locator("#report-total")).to_have_text("5")
    expect(history_rows(page)).to_have_count(5)
    expect(page.locator("#report-page-number")).to_have_text("Page 1 of 1")
    expect(history_row(page, records[0]["id"])).to_have_count(0)
    expect(page.locator("#report-next")).to_be_disabled()


def test_empty_history_controls(history_dashboard):
    page = history_dashboard
    open_reports(page)
    expect(page.locator("#report-history-empty")).to_be_visible()
    expect(page.locator("#report-history-scroll")).to_be_hidden()
    expect(history_rows(page)).to_have_count(0)
    expect(page.locator("#report-history-count")).to_have_text("Showing 0–0 of 0 calculations")
    expect(page.locator("#report-page-number")).to_have_text("Page 0 of 0")
    expect(page.locator("#report-previous")).to_be_disabled()
    expect(page.locator("#report-next")).to_be_disabled()
    select_page_size(page, 5)
    expect(page.locator("#report-history-empty")).to_be_visible()


def test_history_failure_and_retry(history_dashboard, screenshot_dir):
    """Failed page navigation clears stale data and permits a real retry."""
    page = history_dashboard
    seed_records(page, 6)
    open_reports(page)
    select_page_size(page, 5)

    endpoint = re.compile(r"/reports/history\?")
    page.route(endpoint, lambda route: route.fulfill(
        status=500, json={"detail": "Simulated database failure"}
    ))
    page.get_by_role("button", name="Next", exact=True).click()
    expect(page.locator("#reports-error")).to_have_text(
        "Unable to load your calculation report. Please try again."
    )
    expect(page.locator("#reports-content")).to_be_hidden()
    expect(history_rows(page)).to_have_count(0)
    expect(page.locator("#report-total")).to_have_text("")
    assert token_present(page)
    page.screenshot(path=screenshot_dir / "reporting-history-error.png")

    page.unroute(endpoint)
    page.get_by_role("button", name="Refresh report", exact=True).click()
    expect(page.locator("#reports-content")).to_be_visible()
    expect(history_rows(page)).to_have_count(5)
    expect(page.locator("#reports-error")).to_be_hidden()


def test_history_session_rejection_clears_rows(history_dashboard):
    """A 401 from history itself clears credentials and all private content."""
    page = history_dashboard
    add_calculation(page, 12, 3, "divide")
    open_reports(page)

    endpoint = re.compile(r"/reports/history\?")
    page.route(endpoint, lambda route: route.fulfill(
        status=401, json={"detail": "Invalid or missing access token"}
    ))
    page.get_by_label("Rows per page", exact=True).select_option("5")
    expect(page.locator("#reports-status")).to_have_text(
        "Your session has ended. Please sign in again."
    )
    expect(page.locator("#reports-content")).to_be_hidden()
    expect(history_rows(page)).to_have_count(0)
    expect(page.locator("#report-total")).to_have_text("")
    assert not token_present(page)


def test_history_user_isolation(history_dashboard, browser, live_server):
    owner = history_dashboard
    own = add_calculation(owner, 10, 5, "multiply")
    open_reports(owner)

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
        other = add_calculation(other_page, 6, 2, "divide")
        open_reports(other_page)
        expect(history_rows(other_page)).to_have_count(1)
        expect(history_row(other_page, other["id"])).to_be_visible()
        expect(history_row(other_page, own["id"])).to_have_count(0)
        expect(history_row(owner, other["id"])).to_have_count(0)
        expect(history_row(owner, own["id"])).to_be_visible()
    finally:
        other_context.close()


def test_history_mobile_table_scroll(history_dashboard, screenshot_dir):
    page = history_dashboard
    add_calculation(page, 10, 5, "multiply")
    open_reports(page)
    page.set_viewport_size({"width": 375, "height": 812})

    expect(page.locator("#report-history-scroll")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    scroll = page.locator("#report-history-scroll")
    assert scroll.evaluate("(el) => el.scrollWidth > el.clientWidth")
    scroll.evaluate("(el) => { el.scrollLeft = el.scrollWidth; }")
    assert scroll.evaluate("(el) => el.scrollLeft > 0")
    page.screenshot(path=screenshot_dir / "reporting-history-mobile.png", full_page=True)

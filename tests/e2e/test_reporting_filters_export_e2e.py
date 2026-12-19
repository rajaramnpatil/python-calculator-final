"""Test shared report filters and authenticated CSV downloads through Chromium."""

import csv
from datetime import datetime, timezone
import re
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
from playwright.sync_api import expect

from .test_authentication_e2e import token_present
from .test_calculation_bread_e2e import add_calculation, sign_in_dashboard
from .test_reporting_dashboard_e2e import open_reports
from .test_reporting_history_e2e import history_row, history_rows, seed_records


pytestmark = pytest.mark.e2e
CSV_FIELDS = ["id", "type", "a", "b", "result", "created_at"]


@pytest.fixture
def filter_dashboard(page, account):
    sign_in_dashboard(page, account)
    expect(page.locator("#empty-history")).to_be_visible()
    return page


def matches_query(response, path, params):
    url = urlparse(response.url)
    return (
        response.request.method == "GET"
        and url.path == path
        and parse_qs(url.query) == {
            key: [str(value)] for key, value in params.items()
        }
    )


def utc_day(record):
    return datetime.fromisoformat(record["created_at"]).astimezone(timezone.utc).date().isoformat()


def apply_filters(page, filters, *, limit=10):
    """Use the real form and assert that both API requests use identical filters."""
    page.get_by_label("Operation type", exact=True).select_option(filters.get("type", ""))
    page.get_by_label("Start date (UTC)", exact=True).fill(filters.get("start_date", ""))
    page.get_by_label("End date (UTC)", exact=True).fill(filters.get("end_date", ""))
    with page.expect_response(
        lambda r: matches_query(r, "/reports/summary", filters)
    ) as summary, page.expect_response(
        lambda r: matches_query(r, "/reports/history", {"limit": limit, "offset": 0, **filters})
    ) as history:
        page.get_by_role("button", name="Apply filters", exact=True).click()

    assert summary.value.status == history.value.status == 200
    expect(page.locator("#reports-content")).to_be_visible()
    expect(page.locator("#report-export")).to_be_enabled()
    return summary.value.json(), history.value.json()


def reset_filters(page, *, limit=10):
    with page.expect_response(
        lambda r: matches_query(r, "/reports/summary", {})
    ) as response, page.expect_response(
        lambda r: matches_query(r, "/reports/history", {"limit": limit, "offset": 0})
    ) as history:
        page.get_by_role("button", name="Reset filters", exact=True).click()
    assert response.value.status == history.value.status == 200
    expect(page.locator("#report-export")).to_be_enabled()
    expect(page.locator("#report-applied-scope")).to_have_text("All time")
    for id in ("report-filter-type", "report-start-date", "report-end-date"):
        expect(page.locator(f"#{id}")).to_have_value("")
    return response.value.json()


def download_csv(page, filters):
    """Capture the browser download and inspect the genuine server-generated CSV."""
    with page.expect_response(
        lambda r: matches_query(r, "/reports/export", filters)
    ) as response, page.expect_download() as downloaded:
        page.get_by_role("button", name="Download CSV", exact=True).click()

    assert response.value.status == 200
    assert response.value.headers["content-type"].startswith("text/csv")
    assert response.value.headers["cache-control"] == "no-store"
    download = downloaded.value
    assert download.suggested_filename == "calculation-report.csv"
    assert download.failure() is None

    with download.path().open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == CSV_FIELDS
        rows = list(reader)

    expect(page.locator("#report-export-message")).to_have_text("CSV download started.")
    expect(page.locator("#report-export")).to_be_enabled()
    return rows


def test_operation_filter_updates_analytics_and_history(filter_dashboard, screenshot_dir):
    page = filter_dashboard
    first = add_calculation(page, 10, 5, "add")
    second = add_calculation(page, 20, 10, "add")
    other = add_calculation(page, 10, 5, "multiply")
    open_reports(page)

    # A draft must not affect the report or accidentally export old data.
    page.get_by_label("Operation type", exact=True).select_option("add")
    expect(page.locator("#report-export")).to_be_disabled()
    expect(page.locator("#report-export-scope")).to_have_text(
        "Apply filters before downloading the CSV."
    )
    expect(page.locator("#report-total")).to_have_text("3")

    summary, history = apply_filters(page, {"type": "add"})
    assert summary["total"] == history["total"] == 2
    assert [record["id"] for record in history["items"]] == [second["id"], first["id"]]
    expect(page.locator("#report-applied-scope")).to_have_text("Add · All time")
    expect(page.locator("#report-average-result")).to_have_text("22.5")
    expect(page.locator("#report-percent-add")).to_have_text("100%")
    expect(page.locator("#report-percent-multiply")).to_have_text("0%")
    expect(history_rows(page)).to_have_count(2)
    expect(history_row(page, other["id"])).to_have_count(0)
    page.screenshot(path=screenshot_dir / "reporting-operation-filter.png", full_page=True)

    assert reset_filters(page)["total"] == 3
    expect(history_rows(page)).to_have_count(3)
    expect(history_row(page, other["id"])).to_be_visible()


def test_combined_date_and_operation_filters(filter_dashboard, screenshot_dir):
    page = filter_dashboard
    added = add_calculation(page, 7, 5, "add")
    other = add_calculation(page, 8, 2, "divide")
    day = utc_day(added)
    open_reports(page)

    filters = {"type": "add", "start_date": day, "end_date": day}
    summary, history = apply_filters(page, filters)
    assert summary["total"] == history["total"] == 1
    expect(page.locator("#report-applied-scope")).to_have_text(f"Add · {day} to {day}")
    expect(history_row(page, added["id"])).to_be_visible()
    expect(history_row(page, other["id"])).to_have_count(0)

    # Either date may be omitted; the UTC day remains inclusive.
    assert apply_filters(page, {"start_date": day})[0]["total"] >= 1
    assert apply_filters(page, {"end_date": day})[0]["total"] >= 1

    summary, history = apply_filters(page, {"end_date": "2000-01-01"})
    assert summary["total"] == history["total"] == 0
    expect(page.locator("#report-empty")).to_have_text(
        "No calculations match the applied filters."
    )
    expect(page.locator("#report-history-empty")).to_be_visible()
    expect(page.locator("#report-total")).to_have_text("0")
    expect(page.locator("#report-average-result")).to_have_text("—")
    page.screenshot(path=screenshot_dir / "reporting-date-no-matches.png", full_page=True)


@pytest.mark.parametrize("invalid,message,field", [
    ("reversed-date", "End date must be on or after the start date.", "#report-end-date"),
    ("unsupported-type", "Select a valid operation type.", "#report-filter-type"),
])
def test_invalid_filters_stay_client_side(filter_dashboard, screenshot_dir, invalid, message, field):
    page = filter_dashboard
    add_calculation(page, 10, 5, "add")
    open_reports(page)

    requests = []
    page.on("request", lambda req: requests.append(req.url)
            if urlparse(req.url).path in ("/reports/summary", "/reports/history") else None)

    if invalid == "reversed-date":
        page.locator("#report-start-date").fill("2026-12-02")
        page.locator("#report-end-date").fill("2026-12-01")
    else:
        page.locator("#report-filter-type").evaluate(
            "(select) => select.add(new Option('Unsupported', 'unsupported'))"
        )
        page.locator("#report-filter-type").select_option("unsupported")

    page.get_by_role("button", name="Apply filters", exact=True).click()
    expect(page.locator("#report-filter-error")).to_have_text(message)
    expect(page.locator(field)).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#report-total")).to_have_text("1")
    expect(page.locator("#report-export")).to_be_disabled()
    assert not requests
    if invalid == "reversed-date":
        page.screenshot(path=screenshot_dir / "reporting-invalid-date.png", full_page=True)
    assert reset_filters(page)["total"] == 1
    expect(page.locator("#report-filter-error")).to_be_hidden()


def test_filter_pagination_and_refresh_use_applied_filters(filter_dashboard):
    page = filter_dashboard
    records = seed_records(page, 7)
    add_calculation(page, 10, 5, "multiply")
    open_reports(page)

    page.get_by_label("Rows per page", exact=True).select_option("5")
    expect(page.locator("#report-page-number")).to_have_text("Page 1 of 2")
    page.get_by_role("button", name="Next", exact=True).click()
    expect(page.locator("#report-page-number")).to_have_text("Page 2 of 2")

    summary, history = apply_filters(page, {"type": "add"}, limit=5)
    assert summary["total"] == history["total"] == 7
    expect(page.locator("#report-page-number")).to_have_text("Page 1 of 2")

    with page.expect_response(lambda r: matches_query(r, "/reports/history", {
        "limit": 5, "offset": 5, "type": "add",
    })) as next_page:
        page.get_by_role("button", name="Next", exact=True).click()
    assert next_page.value.status == 200
    expect(page.locator("#report-page-number")).to_have_text("Page 2 of 2")
    expect(history_rows(page)).to_have_count(2)
    assert [r["id"] for r in next_page.value.json()["items"]] == [
        records[1]["id"], records[0]["id"],
    ]
    expect(page.locator("#report-total")).to_have_text("7")

    with page.expect_response(lambda r: matches_query(r, "/reports/summary", {"type": "add"})):
        page.get_by_role("button", name="Refresh report", exact=True).click()
    expect(page.locator("#report-export")).to_be_enabled()
    expect(page.locator("#report-page-number")).to_have_text("Page 2 of 2")
    expect(page.locator("#report-filter-type")).to_have_value("add")

    with page.expect_response(lambda r: matches_query(r, "/reports/history", {
        "limit": 20, "offset": 0, "type": "add",
    })):
        page.get_by_label("Rows per page", exact=True).select_option("20")
    expect(history_rows(page)).to_have_count(7)
    assert reset_filters(page, limit=20)["total"] == 8
    expect(history_rows(page)).to_have_count(8)


def test_csv_exports_all_filtered_rows_not_only_current_page(filter_dashboard, screenshot_dir):
    page = filter_dashboard
    records = seed_records(page, 6)
    excluded = add_calculation(page, 10, 5, "multiply")
    open_reports(page)
    page.get_by_label("Rows per page", exact=True).select_option("5")
    expect(history_rows(page)).to_have_count(5)

    dates = [utc_day(record) for record in records]
    filters = {"type": "add", "start_date": min(dates), "end_date": max(dates)}
    apply_filters(page, filters, limit=5)
    page.get_by_role("button", name="Next", exact=True).click()
    expect(history_rows(page)).to_have_count(1)
    expect(page.locator("#report-page-number")).to_have_text("Page 2 of 2")

    rows = download_csv(page, filters)
    assert len(rows) == 6
    assert [int(row["id"]) for row in rows] == [r["id"] for r in reversed(records)]
    assert excluded["id"] not in {int(row["id"]) for row in rows}

    for row, record in zip(rows, reversed(records)):
        assert row["type"] == "add"
        assert float(row["a"]) == record["a"]
        assert float(row["b"]) == record["b"]
        assert float(row["result"]) == record["result"]
        assert datetime.fromisoformat(row["created_at"]) == datetime.fromisoformat(record["created_at"])
    expect(page.locator("#report-page-number")).to_have_text("Page 2 of 2")
    page.screenshot(path=screenshot_dir / "reporting-csv-download.png", full_page=True)


def test_empty_filtered_csv_contains_headers(filter_dashboard):
    page = filter_dashboard
    add_calculation(page, 5, 2, "multiply")
    open_reports(page)
    apply_filters(page, {"type": "subtract"})
    assert download_csv(page, {"type": "subtract"}) == []


def test_csv_export_isolation_between_users(filter_dashboard, browser, live_server):
    owner = filter_dashboard
    own = add_calculation(owner, 10, 5, "add")
    open_reports(owner)

    key = uuid4().hex
    other_account = {
        "username": f"e2e_{key}",
        "email": f"e2e_{key}@example.com",
        "password": "E2eTestPassword!123",
    }
    other_context = browser.new_context(base_url=live_server, accept_downloads=True)
    try:
        other_page = other_context.new_page()
        sign_in_dashboard(other_page, other_account)
        other = add_calculation(other_page, 7, 3, "add")
        open_reports(other_page)

        for page, expected in [(owner, own), (other_page, other)]:
            apply_filters(page, {"type": "add"})
            rows = download_csv(page, {"type": "add"})
            assert [int(row["id"]) for row in rows] == [expected["id"]]
            assert "user_id" not in rows[0]
    finally:
        other_context.close()


@pytest.mark.parametrize("status,message", [
    (422, "Unable to export. Narrow the filters to at most 10,000 records and try again."),
    (500, "Unable to download the CSV. Please try again."),
    (503, "The service is temporarily unavailable. Please try again."),
])
def test_csv_failure_preserves_report_and_allows_retry(filter_dashboard, status, message):
    page = filter_dashboard
    record = add_calculation(page, 8, 2, "divide")
    open_reports(page)
    apply_filters(page, {"type": "divide"})

    endpoint = re.compile(r"/reports/export(?:\?|$)")
    page.route(endpoint, lambda route: route.fulfill(
        status=status, json={"detail": "Simulated export failure"}
    ))
    downloads = []
    page.on("download", lambda download: downloads.append(download))
    page.get_by_role("button", name="Download CSV", exact=True).click()
    expect(page.locator("#report-export-error")).to_have_text(message)
    expect(page.locator("#reports-content")).to_be_visible()
    expect(page.locator("#report-total")).to_have_text("1")
    expect(history_row(page, record["id"])).to_be_visible()
    assert token_present(page)
    assert not downloads

    page.unroute(endpoint)
    rows = download_csv(page, {"type": "divide"})
    assert len(rows) == 1
    expect(page.locator("#report-export-error")).to_be_hidden()


def test_csv_unauthorized_response_clears_session(filter_dashboard):
    page = filter_dashboard
    add_calculation(page, 10, 5, "add")
    open_reports(page)
    page.route(re.compile(r"/reports/export(?:\?|$)"), lambda route: route.fulfill(
        status=401, json={"detail": "Invalid or missing access token"}
    ))
    downloads = []
    page.on("download", lambda download: downloads.append(download))
    page.get_by_role("button", name="Download CSV", exact=True).click()
    expect(page.locator("#reports-status")).to_have_text(
        "Your session has ended. Please sign in again."
    )
    expect(page.locator("#report-filter-panel")).to_be_hidden()
    expect(page.locator("#reports-content")).to_be_hidden()
    expect(history_rows(page)).to_have_count(0)
    expect(page.locator("#report-total")).to_have_text("")
    assert not token_present(page)
    assert not downloads


def test_report_filters_mobile_layout(filter_dashboard, screenshot_dir):
    page = filter_dashboard
    add_calculation(page, 10, 5, "add")
    open_reports(page)
    page.set_viewport_size({"width": 375, "height": 812})
    apply_filters(page, {"type": "add"})
    expect(page.get_by_label("Operation type", exact=True)).to_be_visible()
    expect(page.get_by_label("Start date (UTC)", exact=True)).to_be_visible()
    expect(page.get_by_label("End date (UTC)", exact=True)).to_be_visible()
    expect(page.get_by_role("button", name="Download CSV", exact=True)).to_be_visible()
    expect(history_rows(page)).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.screenshot(path=screenshot_dir / "reporting-filters-mobile.png", full_page=True)

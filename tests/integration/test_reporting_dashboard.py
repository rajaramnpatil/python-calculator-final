"""Verify the report page's public shell, static assets and API separation."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture
def reporting_page_client():
    with (
        patch("main.initialize_database"),
        patch("main.get_engine"),
        patch("main.get_settings") as settings,
    ):
        settings.return_value.log_level = "INFO"
        with TestClient(app) as client:
            yield client


def test_report_page_shell(reporting_page_client):
    response = reporting_page_client.get("/reports")
    assert response.status_code == 200
    assert response.headers["Content-Type"].startswith("text/html")
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    csp = response.headers["Content-Security-Policy"]
    assert "script-src 'self'" in csp
    assert "style-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert "unsafe-inline" not in csp

    for marker in [
        "Calculation reports",
        'id="reports-content" hidden',
        'id="reports-controls" hidden',
        'id="report-total"></dd>',
        'id="report-average-result"></dd>',
        'id="report-meter-add"',
        'id="report-meter-divide"',
        'href="/reports" aria-current="page"',
        "/static/js/reports.js",
        "/static/css/reports.css",
    ]:
        assert marker in response.text


@pytest.mark.parametrize("path", ["/dashboard", "/login"])
def test_report_navigation(reporting_page_client, path):
    response = reporting_page_client.get(path)
    assert response.status_code == 200
    assert 'href="/reports"' in response.text


@pytest.mark.parametrize("path,marker", [
    ("/static/js/reports.js", "/reports/summary"),
    ("/static/css/reports.css", ".summary-grid"),
])
def test_report_static_assets(reporting_page_client, path, marker):
    response = reporting_page_client.get(path)
    assert response.status_code == 200
    assert marker in response.text


def test_report_shell_is_separate_from_protected_apis(reporting_page_client):
    response = reporting_page_client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/reports" not in paths
    for path in ("/reports/summary", "/reports/history", "/reports/export"):
        assert paths[path]["get"]["security"] == [{"HTTPBearer": []}]


def test_report_history_shell(reporting_page_client):
    """Keep the table empty until an authenticated history response arrives."""
    response = reporting_page_client.get("/reports")
    assert response.status_code == 200
    for marker in [
        'id="report-history-panel"',
        'id="report-history-table"',
        'id="report-history-rows"></tbody>',
        'id="report-page-size" disabled',
        '<option value="5">5</option>',
        '<option value="10" selected>10</option>',
        '<option value="20">20</option>',
        '<option value="50">50</option>',
        'id="report-previous"',
        'id="report-next"',
        'id="report-history-count"',
        'id="report-page-number"',
        'Created (UTC)',
        'id="reports-content" hidden',
    ]:
        assert marker in response.text


def test_report_filter_and_export_shell(reporting_page_client):
    """The HTML exposes controls, not private report data or credentials."""
    response = reporting_page_client.get("/reports")
    assert response.status_code == 200
    for marker in [
        'id="report-filter-panel"',
        'aria-labelledby="report-filter-title" hidden',
        'id="report-filter-form" novalidate',
        'id="report-filter-type" disabled',
        'id="report-start-date" type="date"',
        'id="report-end-date" type="date"',
        'id="report-apply-filters"',
        'id="report-reset-filters"',
        'id="report-export"',
        'id="report-export-error"',
        'id="report-applied-scope"',
        'Download CSV',
        'Both dates are inclusive',
        'up to 10,000',
    ]:
        assert marker in response.text
    assert response.headers["Cache-Control"] == "no-store"
    assert "unsafe-inline" not in response.headers["Content-Security-Policy"]

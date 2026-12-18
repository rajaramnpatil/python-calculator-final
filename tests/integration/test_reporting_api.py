"""API validation, authentication, documented contracts and safe errors."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth.dependencies import get_db
from app.auth.tokens import create_access_token
from app.models import User
from app.services.reporting import ReportExportLimitError
from main import app


REPORT_ROUTES = [
    ("/reports/summary", "summarize_calculations"),
    ("/reports/history", "calculation_history"),
    ("/reports/export", "export_calculations"),
]


@pytest.fixture
def report_api_client(jwt_settings):
    db = MagicMock(spec=Session)
    db.get.return_value = User(id=42, username="report_api_user")
    app.dependency_overrides[get_db] = lambda: db

    try:
        with (
            patch("main.initialize_database"),
            patch("main.get_engine"),
            patch("main.get_settings") as settings,
        ):
            settings.return_value.log_level = "INFO"
            with TestClient(app) as client:
                yield client
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def report_headers(jwt_settings):
    return {"Authorization": f"Bearer {create_access_token(42)}"}


@pytest.mark.parametrize("path,service", REPORT_ROUTES)
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer invalid.token"}])
def test_reports_require_authentication(report_api_client, path, service, headers):
    with patch(f"app.routes.reporting.{service}") as mocked:
        response = report_api_client.get(path, headers=headers)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    mocked.assert_not_called()


@pytest.mark.parametrize("path,service", REPORT_ROUTES)
@pytest.mark.parametrize("params", [
    {"type": "power"},
    {"start_date": "not-a-date"},
    {"start_date": "2026-02-01", "end_date": "2026-01-01"},
    {"user_id": 99},
])
def test_report_api_rejects_invalid_filters(
    report_api_client, report_headers, path, service, params
):
    with patch(f"app.routes.reporting.{service}") as mocked:
        response = report_api_client.get(path, params=params, headers=report_headers)
    assert response.status_code == 422
    mocked.assert_not_called()


@pytest.mark.parametrize("params", [
    {"limit": 0}, {"limit": 101}, {"offset": -1}, {"offset": 2_147_483_648},
])
def test_history_api_rejects_invalid_pagination(report_api_client, report_headers, params):
    with patch("app.routes.reporting.calculation_history") as mocked:
        response = report_api_client.get(
            "/reports/history", params=params, headers=report_headers
        )
    assert response.status_code == 422
    mocked.assert_not_called()


@pytest.mark.parametrize("path,service", REPORT_ROUTES)
def test_report_database_error_is_safe(report_api_client, report_headers, path, service):
    with patch(
        f"app.routes.reporting.{service}",
        side_effect=SQLAlchemyError("Private database error"),
    ):
        response = report_api_client.get(path, headers=report_headers)
    assert response.status_code == 500
    assert response.json() == {"detail": "Unable to generate report"}
    assert response.headers["Cache-Control"] == "no-store"
    assert "Private database error" not in response.text


def test_report_export_rejects_excessive_size(report_api_client, report_headers):
    with patch(
        "app.routes.reporting.export_calculations",
        side_effect=ReportExportLimitError("Narrow the report filters."),
    ):
        response = report_api_client.get("/reports/export", headers=report_headers)
    assert response.status_code == 422
    assert response.json() == {"detail": "Narrow the report filters."}
    assert response.headers["Cache-Control"] == "no-store"


def test_report_openapi(report_api_client):
    response = report_api_client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]

    for path, _ in REPORT_ROUTES:
        operation = paths[path]["get"]
        assert operation["security"] == [{"HTTPBearer": []}]
        assert {"type", "start_date", "end_date"}.issubset(
            {parameter["name"] for parameter in operation["parameters"]}
        )

    assert "text/csv" in paths["/reports/export"]["get"]["responses"]["200"]["content"]

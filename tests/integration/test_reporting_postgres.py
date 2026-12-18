"""Real PostgreSQL integration tests covering reports and user ownership."""

import csv
from datetime import datetime, timezone
from io import StringIO
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.auth.dependencies import create_user, get_db
from app.auth.tokens import create_access_token
from app.models import Calculation
from app.schemas import UserCreate
from main import app


pytestmark = pytest.mark.postgres


@pytest.fixture
def reporting_client(postgres_session, jwt_settings):
    app.dependency_overrides[get_db] = lambda: postgres_session

    try:
        with patch("main.initialize_database"), patch("main.get_engine"):
            with TestClient(app) as client:
                yield client
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def owner_headers(postgres_user, jwt_settings):
    return {"Authorization": f"Bearer {create_access_token(postgres_user.id)}"}


@pytest.fixture
def other_headers(postgres_session, postgres_user_data, jwt_settings):
    key = uuid4().hex
    other = create_user(
        postgres_session,
        UserCreate(
            username=f"report_{key}",
            email=f"report_{key}@example.com",
            password=postgres_user_data.password.get_secret_value(),
        ),
    )
    return {"Authorization": f"Bearer {create_access_token(other.id)}"}


def create_record(client, db, headers, operation, a, b, created_at=None):
    """Create through BREAD, with optional deterministic reporting timestamps."""
    response = client.post(
        "/calculations",
        headers=headers,
        json={"type": operation, "a": a, "b": b},
    )
    assert response.status_code == 201
    record = response.json()
    if created_at is not None:
        db.get(Calculation, record["id"]).created_at = created_at
        db.flush()
    return record


def test_empty_report(reporting_client, owner_headers):
    summary = reporting_client.get("/reports/summary", headers=owner_headers)
    assert summary.status_code == 200
    assert summary.headers["Cache-Control"] == "no-store"
    assert summary.json() == {
        "total": 0,
        "operation_counts": {"add": 0, "subtract": 0, "multiply": 0, "divide": 0},
        "average_a": None,
        "average_b": None,
        "average_result": None,
        "minimum_result": None,
        "maximum_result": None,
    }
    history = reporting_client.get("/reports/history", headers=owner_headers)
    assert history.status_code == 200
    assert history.headers["Cache-Control"] == "no-store"
    assert history.json() == {"total": 0, "limit": 20, "offset": 0, "items": []}
    exported = reporting_client.get("/reports/export", headers=owner_headers)
    assert exported.status_code == 200
    assert list(csv.reader(StringIO(exported.text))) == [
        ["id", "type", "a", "b", "result", "created_at"]
    ]


def test_reports_are_owner_scoped_and_share_filters(
    reporting_client, postgres_session, owner_headers, other_headers
):
    client = reporting_client
    db = postgres_session
    first = create_record(
        client, db, owner_headers, "add", 10, 5,
        datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
    )
    second = create_record(
        client, db, owner_headers, "subtract", 10, 5,
        datetime(2026, 1, 1, 23, 59, 59, 999999, tzinfo=timezone.utc),
    )
    third = create_record(
        client, db, owner_headers, "multiply", 10, 5,
        datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc),
    )
    fourth = create_record(
        client, db, owner_headers, "divide", 10, 5,
        datetime(2026, 1, 2, 0, 0, tzinfo=timezone.utc),
    )
    foreign = create_record(
        client, db, other_headers, "add", 100, 200,
        datetime(2026, 1, 1, tzinfo=timezone.utc),
    )

    summary = client.get("/reports/summary", headers=owner_headers)
    assert summary.status_code == 200
    assert summary.json() == {
        "total": 4,
        "operation_counts": {"add": 1, "subtract": 1, "multiply": 1, "divide": 1},
        "average_a": 10.0,
        "average_b": 5.0,
        "average_result": 18.0,
        "minimum_result": 2.0,
        "maximum_result": 50.0,
    }
    assert client.get("/reports/summary", headers=other_headers).json()["total"] == 1

    page1 = client.get("/reports/history", headers=owner_headers, params={"limit": 2})
    page2 = client.get(
        "/reports/history", headers=owner_headers, params={"limit": 2, "offset": 2}
    )
    assert page1.status_code == page2.status_code == 200
    assert page1.json()["total"] == page2.json()["total"] == 4
    assert [row["id"] for row in page1.json()["items"]] == [fourth["id"], third["id"]]
    assert [row["id"] for row in page2.json()["items"]] == [second["id"], first["id"]]

    assert client.get(
        "/reports/history", headers=owner_headers, params={"offset": 99}
    ).json()["items"] == []

    other_history = client.get("/reports/history", headers=other_headers).json()
    assert [row["id"] for row in other_history["items"]] == [foreign["id"]]

    time_filter = {"start_date": "2026-01-01", "end_date": "2026-01-01"}
    assert client.get(
        "/reports/summary", headers=owner_headers, params=time_filter
    ).json()["total"] == 2

    filters = {**time_filter, "type": "add"}
    filtered_summary = client.get("/reports/summary", headers=owner_headers, params=filters)
    assert filtered_summary.status_code == 200
    assert filtered_summary.json() == {
        "total": 1,
        "operation_counts": {"add": 1, "subtract": 0, "multiply": 0, "divide": 0},
        "average_a": 10.0, "average_b": 5.0, "average_result": 15.0,
        "minimum_result": 15.0, "maximum_result": 15.0,
    }
    filtered_history = client.get("/reports/history", headers=owner_headers, params=filters)
    assert filtered_history.status_code == 200
    assert [row["id"] for row in filtered_history.json()["items"]] == [first["id"]]

    exported = client.get("/reports/export", headers=owner_headers, params=filters)
    assert exported.status_code == 200
    assert exported.headers["Content-Type"].startswith("text/csv")
    assert exported.headers["Cache-Control"] == "no-store"
    assert exported.headers["X-Content-Type-Options"] == "nosniff"
    assert exported.headers["Content-Disposition"] == 'attachment; filename="calculation-report.csv"'
    rows = list(csv.DictReader(StringIO(exported.text)))
    assert len(rows) == 1
    assert rows[0]["id"] == str(first["id"])
    assert rows[0]["result"] == "15.0"
    assert "user_id" not in rows[0]

    all_rows = list(csv.DictReader(StringIO(
        client.get("/reports/export", headers=owner_headers).text
    )))
    assert [row["id"] for row in all_rows] == [
        str(fourth["id"]), str(third["id"]), str(second["id"]), str(first["id"]),
    ]
    others = list(csv.DictReader(StringIO(
        client.get("/reports/export", headers=other_headers).text
    )))
    assert [row["id"] for row in others] == [str(foreign["id"])]


def test_reports_reflect_bread_updates_and_deletion(reporting_client, postgres_session, owner_headers):
    record = create_record(reporting_client, postgres_session, owner_headers, "add", 10, 5)
    path = f"/calculations/{record['id']}"
    changed = reporting_client.put(
        path, headers=owner_headers, json={"type": "divide", "a": 20, "b": 4}
    )
    assert changed.status_code == 200
    summary = reporting_client.get("/reports/summary", headers=owner_headers).json()
    assert summary["total"] == 1
    assert summary["operation_counts"] == {"add": 0, "subtract": 0, "multiply": 0, "divide": 1}
    assert summary["average_result"] == 5
    assert reporting_client.delete(path, headers=owner_headers).status_code == 204
    assert reporting_client.get("/reports/summary", headers=owner_headers).json()["total"] == 0


def test_summary_handles_very_large_finite_operands(reporting_client, postgres_session, owner_headers):
    # A direct floating-point sum of these results would overflow.
    for _ in range(2):
        create_record(reporting_client, postgres_session, owner_headers, "multiply", 1e308, 1)

    response = reporting_client.get("/reports/summary", headers=owner_headers)
    assert response.status_code == 200
    summary = response.json()
    assert summary["total"] == 2
    assert summary["average_a"] == pytest.approx(1e308)
    assert summary["average_result"] == pytest.approx(1e308)
    assert summary["minimum_result"] == pytest.approx(1e308)
    assert summary["maximum_result"] == pytest.approx(1e308)

"""Unit tests for report validation, SQL query construction and CSV limits."""

import csv
from datetime import date, datetime, timezone
from decimal import Decimal
from io import StringIO
from sys import float_info
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.models import Calculation
from app.schemas.reporting import HistoryFilters, ReportFilters
from app.services.reporting import (
    ReportExportLimitError,
    calculation_history,
    export_calculations,
    history_statement,
    numeric_average,
    report_conditions,
    summarize_calculations,
)


@pytest.mark.parametrize(
    "params",
    [
        {},
        {"type": "add"},
        {"type": "subtract"},
        {"type": "multiply"},
        {"type": "divide"},
        {"start_date": "2026-01-01"},
        {"end_date": "2026-01-01"},
        {"start_date": "2026-01-01", "end_date": "2026-01-01"},
        {"start_date": "2026-01-01", "end_date": "2026-01-02"},
    ],
)
def test_valid_filters(params):
    assert ReportFilters.model_validate(params).model_dump(
        mode="json", exclude_none=True
    ) == params


@pytest.mark.parametrize(
    "params",
    [
        {"type": "power"},
        {"type": "ADD"},
        {"start_date": "invalid"},
        {"end_date": "2026-02-30"},
        {"start_date": "2026-01-02", "end_date": "2026-01-01"},
        {"user_id": 999},
    ],
)
def test_invalid_filters(params):
    with pytest.raises(ValidationError):
        ReportFilters.model_validate(params)


@pytest.mark.parametrize("params", [
    {"limit": 0}, {"limit": 101}, {"limit": "abc"},
    {"offset": -1}, {"offset": 2_147_483_648}, {"user_id": 999},
])
def test_invalid_history_pagination(params):
    with pytest.raises(ValidationError):
        HistoryFilters.model_validate(params)


def test_default_history_pagination():
    filters = HistoryFilters()
    assert filters.limit == 20
    assert filters.offset == 0


def test_owner_condition_is_always_present():
    statement = select(Calculation).where(*report_conditions(42, ReportFilters()))
    compiled = statement.compile(dialect=postgresql.dialect())
    assert "calculations.user_id =" in str(compiled)
    assert 42 in compiled.params.values()
    assert len(report_conditions(42, ReportFilters())) == 1


def test_optional_conditions_use_inclusive_utc_boundaries():
    filters = ReportFilters(
        type="multiply",
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 2),
    )
    conditions = report_conditions(42, filters)
    assert len(conditions) == 4

    compiled = select(Calculation).where(*conditions).compile(
        dialect=postgresql.dialect()
    )
    sql = str(compiled)
    assert "calculations.user_id =" in sql
    assert "calculations.type =" in sql
    assert "calculations.created_at >=" in sql
    assert "calculations.created_at <=" in sql
    values = list(compiled.params.values())
    assert 42 in values
    assert "multiply" in values
    assert datetime(2026, 1, 1, tzinfo=timezone.utc) in values
    assert datetime(2026, 1, 2, 23, 59, 59, 999999, tzinfo=timezone.utc) in values


def test_history_order():
    statement = history_statement(42, ReportFilters())
    sql = str(statement.compile(dialect=postgresql.dialect()))
    assert "ORDER BY calculations.created_at DESC, calculations.id DESC" in sql


@pytest.mark.parametrize("value,expected", [
    (None, None),
    (Decimal("2.75"), 2.75),
    (Decimal("-2.75"), -2.75),
    (Decimal("1.79769313486232e308"), float_info.max),
    (Decimal("-1.79769313486232e308"), -float_info.max),
])
def test_numeric_average(value, expected):
    assert numeric_average(value) == expected


def test_summary_uses_database_aggregates():
    db = MagicMock(spec=Session)
    db.execute.return_value.mappings.return_value.one.return_value = {
        "total": 2, "add": 1, "subtract": 0, "multiply": 0, "divide": 1,
        "average_a": Decimal("10"),
        "average_b": Decimal("5"),
        "average_result": Decimal("8.5"),
        "minimum_result": 2.0, "maximum_result": 15.0,
    }
    result = summarize_calculations(db, 42, ReportFilters())
    assert result.model_dump() == {
        "total": 2,
        "operation_counts": {"add": 1, "subtract": 0, "multiply": 0, "divide": 1},
        "average_a": 10.0, "average_b": 5.0, "average_result": 8.5,
        "minimum_result": 2.0, "maximum_result": 15.0,
    }
    statement = db.execute.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    assert "avg(CAST(" in str(compiled)
    assert "FILTER (WHERE" in str(compiled)
    assert 42 in compiled.params.values()
    db.commit.assert_not_called()


def test_history_uses_total_and_bounded_query():
    db = MagicMock(spec=Session)
    db.scalar.return_value = 25
    db.scalars.return_value.all.return_value = []
    result = calculation_history(db, 42, HistoryFilters(limit=5, offset=25))
    assert result.model_dump() == {
        "total": 25, "limit": 5, "offset": 25, "items": [],
    }
    statement = db.scalars.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    assert "LIMIT" in str(compiled)
    assert "OFFSET" in str(compiled)
    assert {42, 5, 25}.issubset(compiled.params.values())
    db.commit.assert_not_called()


@pytest.fixture
def sample_record():
    return SimpleNamespace(
        id=7, type="divide", a=10.0, b=5.0, result=2.0,
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def test_csv_columns_and_rows(sample_record):
    db = MagicMock(spec=Session)
    db.scalars.return_value.all.return_value = [sample_record]
    content = export_calculations(db, 42, ReportFilters())
    rows = list(csv.reader(StringIO(content)))
    assert rows == [
        ["id", "type", "a", "b", "result", "created_at"],
        ["7", "divide", "10.0", "5.0", "2.0", "2026-01-01T00:00:00+00:00"],
    ]
    db.commit.assert_not_called()


def test_empty_csv_has_headers():
    db = MagicMock(spec=Session)
    db.scalars.return_value.all.return_value = []
    rows = list(csv.reader(StringIO(export_calculations(db, 42, ReportFilters()))))
    assert rows == [["id", "type", "a", "b", "result", "created_at"]]


def test_export_limit_rejects_instead_of_silent_truncation(monkeypatch, sample_record):
    monkeypatch.setattr("app.services.reporting.MAX_EXPORT_ROWS", 1)
    db = MagicMock(spec=Session)
    db.scalars.return_value.all.return_value = [sample_record, sample_record]
    with pytest.raises(ReportExportLimitError, match="Narrow the report filters"):
        export_calculations(db, 42, ReportFilters())
    statement = db.scalars.call_args.args[0]
    assert 2 in statement.compile(dialect=postgresql.dialect()).params.values()

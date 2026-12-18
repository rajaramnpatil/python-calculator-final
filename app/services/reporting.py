"""Read-only, user-scoped reporting queries and CSV serialization."""

import csv
from datetime import datetime, time, timezone
from decimal import Decimal
from io import StringIO
from sys import float_info

from sqlalchemy import Numeric, cast, func, select
from sqlalchemy.orm import Session

from app.models import Calculation
from app.schemas.reporting import (
    HistoryFilters,
    OperationCounts,
    ReportFilters,
    ReportHistory,
    ReportSummary,
)


MAX_EXPORT_ROWS = 10_000


class ReportExportLimitError(ValueError):
    """Raised when an export is too large for a bounded response."""


def report_conditions(user_id: int, filters: ReportFilters):
    """Build one shared set of conditions; owner is never client supplied."""

    conditions = [Calculation.user_id == user_id]

    if filters.type is not None:
        conditions.append(Calculation.type == filters.type)

    if filters.start_date is not None:
        start = datetime.combine(filters.start_date, time.min, timezone.utc)
        conditions.append(Calculation.created_at >= start)

    if filters.end_date is not None:
        end = datetime.combine(filters.end_date, time.max, timezone.utc)
        conditions.append(Calculation.created_at <= end)

    return conditions


def numeric_average(value: Decimal | None) -> float | None:
    """Convert a numeric average to a finite double-precision value."""

    if value is None:
        return None

    # PostgreSQL's float-to-numeric conversion can round a value near the
    # largest representable float upward. A mean cannot exceed the original
    # finite operand range, so bound that conversion before returning JSON.
    return float(max(-float_info.max, min(float_info.max, value)))


def summarize_calculations(
    db: Session, user_id: int, filters: ReportFilters
) -> ReportSummary:
    """Aggregate in PostgreSQL rather than loading all rows into Python."""

    statement = select(
        func.count(Calculation.id).label("total"),
        func.count(Calculation.id).filter(Calculation.type == "add").label("add"),
        func.count(Calculation.id).filter(Calculation.type == "subtract").label("subtract"),
        func.count(Calculation.id).filter(Calculation.type == "multiply").label("multiply"),
        func.count(Calculation.id).filter(Calculation.type == "divide").label("divide"),
        # Numeric accumulation avoids overflowing a sum of finite floats.
        func.avg(cast(Calculation.a, Numeric)).label("average_a"),
        func.avg(cast(Calculation.b, Numeric)).label("average_b"),
        func.avg(cast(Calculation.result, Numeric)).label("average_result"),
        func.min(Calculation.result).label("minimum_result"),
        func.max(Calculation.result).label("maximum_result"),
    ).where(*report_conditions(user_id, filters))

    row = db.execute(statement).mappings().one()

    return ReportSummary(
        total=row["total"],
        operation_counts=OperationCounts(
            add=row["add"],
            subtract=row["subtract"],
            multiply=row["multiply"],
            divide=row["divide"],
        ),
        average_a=numeric_average(row["average_a"]),
        average_b=numeric_average(row["average_b"]),
        average_result=numeric_average(row["average_result"]),
        minimum_result=row["minimum_result"],
        maximum_result=row["maximum_result"],
    )


def history_statement(user_id: int, filters: ReportFilters):
    """Use stable newest-first ordering, including for equal timestamps."""

    return (
        select(Calculation)
        .where(*report_conditions(user_id, filters))
        .order_by(Calculation.created_at.desc(), Calculation.id.desc())
    )


def calculation_history(
    db: Session, user_id: int, filters: HistoryFilters
) -> ReportHistory:
    """Return a bounded page and the total matching row count."""

    total = db.scalar(
        select(func.count(Calculation.id)).where(
            *report_conditions(user_id, filters)
        )
    )
    statement = history_statement(user_id, filters).offset(
        filters.offset
    ).limit(filters.limit)

    return ReportHistory(
        total=total,
        limit=filters.limit,
        offset=filters.offset,
        items=list(db.scalars(statement).all()),
    )


def export_calculations(
    db: Session, user_id: int, filters: ReportFilters
) -> str:
    """Export filtered history, never silently truncating a large report."""

    statement = history_statement(user_id, filters).limit(MAX_EXPORT_ROWS + 1)
    records = db.scalars(statement).all()

    if len(records) > MAX_EXPORT_ROWS:
        raise ReportExportLimitError(
            "Too many calculations to export. Narrow the report filters."
        )

    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["id", "type", "a", "b", "result", "created_at"])

    for record in records:
        # Only server-generated IDs, supported operation names, numeric
        # values and timestamps are exported; no user-supplied text fields.
        writer.writerow([
            record.id,
            record.type,
            record.a,
            record.b,
            record.result,
            record.created_at.astimezone(timezone.utc).isoformat(),
        ])

    return output.getvalue()

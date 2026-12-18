"""Authenticated APIs for calculation analytics, history and export."""

import logging
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import get_db
from app.auth.tokens import CurrentUser
from app.schemas.reporting import (
    HistoryFilters,
    ReportFilters,
    ReportHistory,
    ReportSummary,
)
from app.services.reporting import (
    ReportExportLimitError,
    calculation_history,
    export_calculations,
    summarize_calculations,
)


logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
    responses={
        401: {"description": "Invalid or missing access token"},
        422: {"description": "Invalid report filters or export limit exceeded"},
        500: {"description": "Report generation failed"},
        503: {"description": "Authentication unavailable"},
    },
)

DatabaseSession = Annotated[Session, Depends(get_db)]
NO_STORE = {"Cache-Control": "no-store"}


@contextmanager
def handle_report_errors():
    """Return safe API errors without disclosing database details."""

    try:
        yield

    except ReportExportLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
            headers=NO_STORE,
        ) from None

    except SQLAlchemyError:
        logger.error("Report database operation failed")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to generate report",
            headers=NO_STORE,
        ) from None


@router.get("/summary", response_model=ReportSummary)
def summary(
    filters: Annotated[ReportFilters, Query()],
    db: DatabaseSession,
    current_user: CurrentUser,
    response: Response,
):
    """Return statistics for the authenticated user's matching calculations."""

    response.headers.update(NO_STORE)

    with handle_report_errors():
        return summarize_calculations(db, current_user.id, filters)


@router.get("/history", response_model=ReportHistory)
def history(
    filters: Annotated[HistoryFilters, Query()],
    db: DatabaseSession,
    current_user: CurrentUser,
    response: Response,
):
    """Return a paginated, filtered history for the authenticated user."""

    response.headers.update(NO_STORE)

    with handle_report_errors():
        return calculation_history(db, current_user.id, filters)


@router.get(
    "/export",
    response_class=Response,
    responses={200: {"content": {"text/csv": {"schema": {"type": "string"}}}}},
)
def export(
    filters: Annotated[ReportFilters, Query()],
    db: DatabaseSession,
    current_user: CurrentUser,
):
    """Download all matching history up to the documented 10,000-row limit."""

    with handle_report_errors():
        content = export_calculations(db, current_user.id, filters)

    return Response(
        content=content,
        media_type="text/csv",
        headers={
            **NO_STORE,
            "Content-Disposition": 'attachment; filename="calculation-report.csv"',
            "X-Content-Type-Options": "nosniff",
        },
    )

"""Validated filters and response schemas for calculation reports."""

from datetime import date
from typing import Literal, Self

from pydantic import Field, FiniteFloat, model_validator

from app.schemas.base import BaseSchema
from app.schemas.calculation import CalculationRead


Operation = Literal["add", "subtract", "multiply", "divide"]


class ReportFilters(BaseSchema):
    """Filter an owner's calculations by operation and UTC creation date."""

    type: Operation | None = None
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> Self:
        """Reject a reversed date range; either date may be omitted."""

        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):
            raise ValueError("Start date must not be after end date")

        return self


class HistoryFilters(ReportFilters):
    """Bound the size and offset of a history page."""

    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=2_147_483_647)


class OperationCounts(BaseSchema):
    """Include all four operations, even when their count is zero."""

    add: int = Field(ge=0)
    subtract: int = Field(ge=0)
    multiply: int = Field(ge=0)
    divide: int = Field(ge=0)


class ReportSummary(BaseSchema):
    """Aggregate statistics; numeric metrics are null for an empty report."""

    total: int = Field(ge=0)
    operation_counts: OperationCounts
    average_a: FiniteFloat | None
    average_b: FiniteFloat | None
    average_result: FiniteFloat | None
    minimum_result: FiniteFloat | None
    maximum_result: FiniteFloat | None


class ReportHistory(BaseSchema):
    """One page of matching records and the total number of matches."""

    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    items: list[CalculationRead]

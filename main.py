"""FastAPI application for secure user management."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import (
    Depends,
    FastAPI,
    HTTPException,
    Request,
    status
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from starlette.concurrency import run_in_threadpool

from app.auth import get_db
from app.config import get_settings
from app.database import get_engine
from app.database_init import initialize_database
from app.routes import calculation_router, user_router
from app.routes.pages import router as page_router
from app.routes.reporting import router as report_router


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Manage application startup and shutdown."""

    settings = get_settings()

    logging.basicConfig(
        level=settings.log_level,
        format=(
            "%(asctime)s - %(name)s - "
            "%(levelname)s - %(message)s"
        )
    )

    logger.info("Starting FastAPI application")

    engine = get_engine()

    try:
        await run_in_threadpool(initialize_database)

        logger.info("Application startup completed")

        yield

    finally:
        await run_in_threadpool(engine.dispose)

        logger.info("Application shutdown completed")


app = FastAPI(
    title="FastAPI User and Calculation REST API",
    description=(
        "Secure REST API for user registration, login "
        "and calculation BREAD operations using FastAPI, "
        "SQLAlchemy, Pydantic, JWT and PostgreSQL."
    ),
    version="1.0.0",
    lifespan=lifespan
)


app.mount(
    "/static",
    StaticFiles(directory=Path(__file__).resolve().parent / "app" / "static"),
    name="static"
)


DatabaseSession = Annotated[
    Session,
    Depends(get_db)
]


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError
):
    """Return validation errors without exposing input values."""

    errors = [
        {
            "loc": error["loc"],
            "msg": "Invalid or missing field value",
            "type": error["type"]
        }
        for error in exc.errors()
    ]

    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": errors}
    )


@app.get("/")
def root():
    """Return application information."""

    return {
        "message": "Welcome to Secure User Management API",
        "version": app.version
    }


@app.get("/health")
def health_check():
    """Verify that the application is running."""

    return {"status": "healthy"}


@app.get("/ready")
def readiness_check(db: DatabaseSession):
    """Verify PostgreSQL connectivity."""

    try:
        db.execute(text("SELECT 1"))

    except SQLAlchemyError:
        logger.error("Database readiness check failed")

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable"
        ) from None

    return {"status": "ready"}

# Register application routers
app.include_router(page_router)
app.include_router(user_router)
app.include_router(calculation_router)
app.include_router(report_router)

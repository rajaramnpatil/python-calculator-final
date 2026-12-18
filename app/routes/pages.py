"""HTML pages for authentication and calculation management."""

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates


router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(
    directory=Path(__file__).resolve().parents[1] / "templates"
)

PAGE_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "connect-src 'self'; img-src 'self'; object-src 'none'; "
        "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


@router.get("/register", response_class=HTMLResponse)
def registration_page(request: Request):
    """Render the registration form."""

    return templates.TemplateResponse(
        request=request,
        name="register.html",
        headers=PAGE_HEADERS,
    )


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    """Render the login form."""

    return templates.TemplateResponse(
        request=request,
        name="login.html",
        headers=PAGE_HEADERS,
    )


@router.get("/dashboard", response_class=HTMLResponse)
def calculation_dashboard(request: Request):
    """Render the dashboard shell; protected data comes from authenticated APIs."""

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        headers=PAGE_HEADERS,
    )


@router.get("/reports", response_class=HTMLResponse)
def reporting_page(request: Request):
    """Render the private report shell; data is loaded through JWT-protected APIs."""

    return templates.TemplateResponse(
        request=request,
        name="reports.html",
        headers=PAGE_HEADERS,
    )

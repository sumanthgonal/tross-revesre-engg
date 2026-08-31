"""LinkedIn Public Profile API.

Retrieves LinkedIn profile data over plain HTTP with no browser and no
authenticated session, and reports per-field what it could and could not obtain.
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.exceptions import HTTPException

from app.api.profile import router as profile_router

app = FastAPI(
    title="LinkedIn Public Profile API",
    version="1.0.0",
    description=(
        "Structured JSON for a LinkedIn profile URL, extracted from LinkedIn's "
        "publicly served representation using direct HTTP requests -- no browser "
        "automation and no authenticated session.\n\n"
        "LinkedIn redacts several fields for unauthenticated clients. Rather than "
        "returning bare nulls, every response carries `meta.field_availability` "
        "explaining, per field, whether the value was available, partial, "
        "redacted by LinkedIn, unavailable, or genuinely empty."
    ),
)
app.include_router(profile_router)


@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc: HTTPException):
    """Render errors in the documented {error, detail} shape."""
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return JSONResponse(status_code=exc.status_code, content=exc.detail)
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": "error", "detail": str(exc.detail)},
    )


@app.get("/health", summary="Liveness probe")
async def health():
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
async def root():
    return {
        "service": "LinkedIn Public Profile API",
        "docs": "/docs",
        "example": "/v1/profile?url=https://www.linkedin.com/in/satyanadella",
    }

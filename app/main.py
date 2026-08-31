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
        "publicly served representation using direct HTTP requests \u2014 **no browser "
        "automation and no authenticated session.** The service holds no credentials.\n\n"
        "---\n\n"
        "### \u26a0\ufe0f Read this before clicking *Try it out*\n\n"
        "**Scope limit:** LinkedIn serves public structured data for **Influencer "
        "and public-figure profiles only.** Ordinary member profiles return an auth "
        "wall with no data, reported here as `403 profile_not_public`. Retrying "
        "does not help \u2014 the data is not sent.\n\n"
        "**Host limit:** LinkedIn also soft-blocks this host's datacenter IP range, "
        "so `source=live` is unreliable from here even for profiles that do work.\n\n"
        "**To see a full response, set `source` to `sample`.** That serves a real "
        "captured page through the identical pipeline, labelled as such in "
        "`meta.source`. Captures are held for: `williamhgates`, `satyanadella`, "
        "`jeffweiner08`.\n\n"
        "A failed live fetch never silently falls back to a sample \u2014 the block "
        "surfaces as an honest error instead.\n\n"
        "---\n\n"
        "### Field availability\n\n"
        "LinkedIn redacts several fields for unauthenticated clients, so a `null` is "
        "ambiguous on its own. Every response carries `meta.field_availability` "
        "explaining, per field, which of these applies:\n\n"
        "| Status | Meaning |\n"
        "|---|---|\n"
        "| `available` | Extracted cleanly. |\n"
        "| `partial` | Some components present, others redacted or truncated. |\n"
        "| `redacted` | Present but asterisk-masked by LinkedIn. |\n"
        "| `unavailable` | Absent from the public representation entirely. |\n"
        "| `empty` | Key present with no entries \u2014 see the `note`. |\n\n"
        "`confidence` is derived from `source`, not hand-assigned: `json_ld` \u2192 high, "
        "`og_meta` / `title_parse` \u2192 medium.\n\n"
        "Source: https://github.com/sumanthgonal/tross-revesre-engg"
    )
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

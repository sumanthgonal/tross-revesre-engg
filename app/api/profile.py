"""The /v1/profile endpoint."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query

from app.extractors.jsonld import extract_graph, find_person
from app.models.schema import ErrorResponse, Meta, ProfileResponse
from app.normalizers.profile import normalize
from app.services.cache import cache
from app.services.fetcher import FetchError, fetch_profile_html
from app.utils.linkedin_url import InvalidProfileURL, parse_profile_url

router = APIRouter()


@router.get(
    "/v1/profile",
    response_model=ProfileResponse,
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
    },
    summary="Fetch a LinkedIn profile as structured JSON",
)
async def get_profile(
    url: str = Query(..., description="A LinkedIn profile URL, e.g. https://www.linkedin.com/in/satyanadella"),
    refresh: bool = Query(False, description="Bypass the cache for this request."),
):
    try:
        vanity, canonical_url = parse_profile_url(url)
    except InvalidProfileURL as exc:
        raise HTTPException(
            status_code=400,
            detail={"error": "invalid_url", "detail": str(exc)},
        ) from exc

    if refresh:
        cache.clear()

    async def build():
        html = await fetch_profile_html(canonical_url)
        person = find_person(extract_graph(html))
        if person is None:
            # The page loaded but carried no Person node -- typically an
            # interstitial or a profile withheld from unauthenticated clients.
            raise LookupError(
                "The page returned no public profile data. LinkedIn withholds "
                "some profiles entirely from unauthenticated requests."
            )
        data, availability, coverage = normalize(person, html, canonical_url)
        return {
            "data": data,
            "availability": availability,
            "coverage": coverage,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    try:
        result, was_cached = await cache.get_or_fetch(vanity, build)
    except FetchError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"error": exc.error_code, "detail": str(exc)},
        ) from exc
    except LookupError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": "no_public_data", "detail": str(exc)},
        ) from exc

    return ProfileResponse(
        data=result["data"],
        meta=Meta(
            cached=was_cached,
            fetched_at=result["fetched_at"],
            source_url=canonical_url,
            coverage=result["coverage"],
            field_availability=result["availability"],
        ),
    )

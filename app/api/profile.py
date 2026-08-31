"""The /v1/profile endpoint."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query

from app.extractors.jsonld import extract_graph, find_person
from app.models.schema import ErrorResponse, Meta, ProfileResponse, RetrievalSource
from app.normalizers.profile import normalize
from app.services.cache import cache
from app.services import samples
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
    description=(
        "Returns profile data plus a per-field availability report.\n\n"
        "**From the deployed instance, set `source` to `sample`** \u2014 LinkedIn blocks "
        "this host's IP range, so `live` returns `429`. Captures are held for "
        "`williamhgates`, `satyanadella` and `jeffweiner08`."
    ),
)
async def get_profile(
    url: str = Query(
        ...,
        description="A LinkedIn profile URL.",
        examples=["https://www.linkedin.com/in/williamhgates"],
    ),
    refresh: bool = Query(False, description="Bypass the cache for this request."),
    source: RetrievalSource = Query(
        RetrievalSource.LIVE,
        description=(
            "'live' fetches from LinkedIn. 'sample' serves a stored capture through "
            "the same pipeline, for use where LinkedIn soft-blocks the host's IP "
            "range. A failed live fetch never falls back to a sample."
        ),
    ),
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
        if source is RetrievalSource.SAMPLE:
            html = samples.load(vanity)
            if html is None:
                raise FileNotFoundError(
                    f"No stored capture for {vanity!r}. "
                    f"Available: {', '.join(samples.available())}"
                )
        else:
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

    cache_key = f"{source.value}:{vanity}"
    try:
        result, was_cached = await cache.get_or_fetch(cache_key, build)
    except FetchError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"error": exc.error_code, "detail": str(exc)},
        ) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"error": "sample_not_found", "detail": str(exc)},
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
            source=source,
            captured_at=samples.CAPTURED_AT if source is RetrievalSource.SAMPLE else None,
            fetched_at=result["fetched_at"],
            source_url=canonical_url,
            coverage=result["coverage"],
            field_availability=result["availability"],
        ),
    )

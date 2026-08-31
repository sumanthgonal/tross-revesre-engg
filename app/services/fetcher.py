"""Unauthenticated retrieval of LinkedIn public profile pages.

Sends no cookies and no credentials. The only header that matters is a
browser-shaped User-Agent, without which LinkedIn returns an interstitial rather
than the profile page.
"""
from __future__ import annotations

import httpx

from app.config import REQUEST_TIMEOUT, USER_AGENT


class FetchError(Exception):
    """Base class carrying an HTTP status for the API layer to surface."""

    status_code = 502
    error_code = "upstream_error"


class ProfileNotFound(FetchError):
    status_code = 404
    error_code = "profile_not_found"


class RateLimited(FetchError):
    status_code = 429
    error_code = "rate_limited"


class UpstreamUnavailable(FetchError):
    status_code = 502
    error_code = "upstream_unavailable"


_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


async def fetch_profile_html(url: str) -> str:
    """GET a public profile page, mapping transport failures to typed errors."""
    try:
        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT, follow_redirects=True, headers=_HEADERS
        ) as client:
            response = await client.get(url)
    except httpx.TimeoutException as exc:
        raise UpstreamUnavailable(f"Timed out after {REQUEST_TIMEOUT}s.") from exc
    except httpx.HTTPError as exc:
        raise UpstreamUnavailable(f"Transport error: {exc}") from exc

    # 999 is LinkedIn's non-standard soft-block response.
    if response.status_code in (429, 999):
        raise RateLimited(
            "LinkedIn is rate-limiting this client. The service does not retry "
            "or rotate identity; try again later."
        )
    if response.status_code == 404:
        raise ProfileNotFound("No public profile exists at that URL.")
    if response.status_code >= 400:
        raise UpstreamUnavailable(f"LinkedIn returned HTTP {response.status_code}.")

    return response.text

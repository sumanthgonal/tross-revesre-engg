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


class ProfileNotPublic(FetchError):
    """The profile exists but is withheld from unauthenticated clients.

    LinkedIn signals this with the same HTTP 999 it uses for soft blocks, so the
    two are told apart by the body: an auth wall is a ~1.5KB page with no
    JSON-LD, while a genuine soft block is returned for profiles that otherwise
    serve fine. Conflating them would report an unavailable profile as a
    transient rate limit and invite pointless retries.
    """

    status_code = 403
    error_code = "profile_not_public"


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

    # 999 is LinkedIn's non-standard block response, used both for auth walls
    # and for soft blocks. Distinguish them by the body.
    if response.status_code in (429, 999):
        body = response.text or ""
        if len(body) < 5000 and "application/ld+json" not in body:
            raise ProfileNotPublic(
                "LinkedIn does not serve this profile to unauthenticated clients. "
                "Only profiles LinkedIn publishes publicly (typically Influencer "
                "and other public-figure accounts) carry public structured data; "
                "ordinary member profiles are auth-walled. Retrying will not help, "
                "and this service does not authenticate."
            )
        raise RateLimited(
            f"LinkedIn returned HTTP {response.status_code} (soft block) for this "
            "host's IP address. This is an IP-level block, not a per-request quota: "
            "it affects every profile requested from this host, not just this one. "
            "Cloud and datacenter ranges are blocked persistently; other addresses "
            "may be blocked temporarily after repeated requests. The service does "
            "not retry, rotate identity, or proxy around this. "
            "Use source=sample to exercise the pipeline against a stored capture."
        )
    if response.status_code == 404:
        raise ProfileNotFound("No public profile exists at that URL.")
    if response.status_code >= 400:
        raise UpstreamUnavailable(f"LinkedIn returned HTTP {response.status_code}.")

    return response.text

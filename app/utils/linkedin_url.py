"""Validation and canonicalisation of LinkedIn profile URLs."""
from __future__ import annotations

import re
from urllib.parse import urlparse, unquote

# Accepts www., bare, and country subdomains (in.linkedin.com, uk.linkedin.com).
_HOST = re.compile(r"^(?:[a-z]{2,3}\.)?linkedin\.com$", re.I)
# Vanity names may contain unicode; the checks that matter are "no slash, no
# whitespace, no query/fragment delimiter", which keep URL construction safe.
_VANITY = re.compile(r"^[^/\s?#]{1,120}$")


class InvalidProfileURL(ValueError):
    """Raised when the input is not a usable LinkedIn profile URL."""


def parse_profile_url(raw: str) -> tuple[str, str]:
    """Return (vanity_name, canonical_url) for a LinkedIn profile URL.

    Tolerates the shapes users actually paste: missing scheme, country
    subdomains, trailing slashes, tracking query strings, /pub/ legacy paths and
    percent-encoded unicode vanity names.
    """
    if not raw or not raw.strip():
        raise InvalidProfileURL("URL is empty.")

    candidate = raw.strip()
    if not re.match(r"^https?://", candidate, re.I):
        candidate = "https://" + candidate

    parsed = urlparse(candidate)
    if not _HOST.match(parsed.netloc or ""):
        raise InvalidProfileURL(
            f"Not a LinkedIn host: {parsed.netloc or raw!r}. "
            "Expected a linkedin.com profile URL."
        )

    segments = [seg for seg in (parsed.path or "").split("/") if seg]
    # /in/<vanity> is current; /pub/<vanity> is the legacy public form.
    if len(segments) < 2 or segments[0].lower() not in ("in", "pub"):
        raise InvalidProfileURL(
            "URL must be a profile path such as /in/<name>. "
            f"Got: {parsed.path or '/'!r}"
        )

    vanity = unquote(segments[1]).strip()
    if not _VANITY.match(vanity):
        raise InvalidProfileURL(f"Unusable profile identifier: {vanity!r}")

    return vanity, f"https://www.linkedin.com/in/{segments[1]}"

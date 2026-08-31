"""Runtime configuration, all overridable by environment variable."""
from __future__ import annotations

import os

# Conservative defaults. This service makes one unauthenticated GET per
# cache miss and does not crawl, enumerate, or retry aggressively.
REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "20"))
CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "3600"))
CACHE_MAX_ENTRIES = int(os.getenv("CACHE_MAX_ENTRIES", "500"))
USER_AGENT = os.getenv(
    "USER_AGENT",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
)

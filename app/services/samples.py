"""Captured LinkedIn pages, served on explicit request only.

LinkedIn soft-blocks datacenter IP ranges, so a deployed instance is often
unable to reach LinkedIn even though the same code succeeds from a residential
connection. These captures let the full pipeline be exercised and evaluated in
that situation.

Two rules keep this honest:

1. A sample is served only when explicitly requested (`source=sample`). A failed
   live fetch never silently falls back to one -- that would present cached data
   as a live result.
2. Every sample-backed response is labelled as such in `meta.source`, with the
   capture date.
"""
from __future__ import annotations

import pathlib

SAMPLE_DIR = pathlib.Path(__file__).resolve().parent.parent / "samples"

# Date the pages in app/samples/ were captured from live LinkedIn.
CAPTURED_AT = "2025-08-31"


def available() -> list[str]:
    return sorted(p.stem for p in SAMPLE_DIR.glob("*.html"))


def load(vanity: str) -> str | None:
    """Return the captured page for a vanity name, or None if not held."""
    path = SAMPLE_DIR / f"{vanity}.html"
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8", errors="replace")

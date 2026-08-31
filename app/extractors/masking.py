"""Detection of LinkedIn's asterisk redaction.

LinkedIn serves logged-out clients a JSON-LD payload in which certain fields are
replaced by asterisks that preserve the original word shape, e.g.

    "jobTitle": ["******** *** ***", "****** ***** ** ********"]

Detecting this is what lets the API distinguish *redacted* (LinkedIn withheld it)
from *unavailable* (never present in the public representation) from *empty*
(genuinely nothing there). That distinction is the point of the whole service, so
it lives here as one primitive rather than ad hoc at each call site.
"""
from __future__ import annotations

CLEAN = "clean"
MASKED = "masked"
PARTIAL = "partial"


def mask_state(value: object) -> str:
    """Classify a scalar as CLEAN, MASKED (entirely redacted) or PARTIAL.

    A value is MASKED when every non-space character is an asterisk. PARTIAL
    covers the defensive case of a run of three or more asterisks embedded in
    otherwise real text -- not observed in captured samples, but cheap to catch
    so that a change in LinkedIn's redaction style degrades a field instead of
    silently emitting asterisks as if they were data.
    """
    if not isinstance(value, str):
        return CLEAN
    text = value.strip()
    if not text:
        return CLEAN
    condensed = text.replace(" ", "")
    if condensed and all(char == "*" for char in condensed):
        return MASKED
    if "***" in text:
        return PARTIAL
    return CLEAN


def is_masked(value: object) -> bool:
    """True when the value carries no usable information."""
    return mask_state(value) == MASKED


def clean_or_none(value: object) -> str | None:
    """Return the trimmed string, or None when redacted/blank.

    Never returns asterisks. Any caller reading a scalar out of the public
    payload should route it through here so redaction cannot leak into a
    response as though it were real data.
    """
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or mask_state(text) in (MASKED, PARTIAL):
        return None
    return text

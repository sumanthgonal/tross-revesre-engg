"""Normalisation of the public representation into the API schema.

Two rules govern this module:

1. Every field is extracted inside its own guard. A field that raises degrades
   to `unavailable` with the exception recorded; it never fails the request.
2. Provenance is recorded at the point of extraction, not inferred afterwards,
   so `meta.field_availability` always describes what actually happened.
"""
from __future__ import annotations

from typing import Any, Callable

from app.extractors import metadata as md
from app.extractors.masking import clean_or_none, is_masked
from app.models.schema import (
    Coverage,
    Education,
    Experience,
    FieldAvailability,
    FieldStatus,
    ProfileData,
    Source,
)

# Fields LinkedIn does not expose to unauthenticated clients at all. Kept
# explicit so the response can state *why* they are absent rather than emitting
# a bare empty list that reads as "this person has none".
_NEVER_PUBLIC = {
    "skills": "Not present in LinkedIn's public structured data; requires an authenticated session.",
    "certifications": "Not present in LinkedIn's public structured data; requires an authenticated session.",
}


class _Builder:
    """Accumulates field values alongside their provenance."""

    def __init__(self) -> None:
        self.values: dict[str, Any] = {}
        self.availability: dict[str, FieldAvailability] = {}

    def field(self, name: str, extractor: Callable[[], tuple[Any, FieldAvailability]]) -> None:
        """Run one field extractor under isolation."""
        try:
            value, availability = extractor()
        except Exception as exc:  # noqa: BLE001 - deliberate: isolate per field
            self.values[name] = None
            self.availability[name] = FieldAvailability(
                status=FieldStatus.UNAVAILABLE,
                note=f"Extractor error: {type(exc).__name__}: {exc}",
            )
            return
        self.values[name] = value
        self.availability[name] = availability


def _about(person: dict):
    """Extract the About text, flagging LinkedIn's truncation.

    The public JSON-LD carries a shortened `description` ending in an ellipsis;
    the full About section is not served to unauthenticated clients. Reporting
    this as `partial` keeps the response honest about holding a prefix rather
    than the whole text.
    """
    def extract():
        raw = person.get("description")
        if raw is None:
            return None, FieldAvailability.unavailable("No description in public data.")
        cleaned = clean_or_none(raw)
        if cleaned is None:
            return None, FieldAvailability.redacted()
        if cleaned.endswith(("\u2026", "...")):
            return cleaned, FieldAvailability.partial(
                Source.JSON_LD,
                "Truncated by LinkedIn; the full About text is not served to "
                "unauthenticated clients.",
            )
        return cleaned, FieldAvailability.available(Source.JSON_LD)
    return extract


def _scalar(person: dict, key: str, note_if_missing: str):
    """Extract a JSON-LD scalar, distinguishing redacted from absent."""
    def extract():
        raw = person.get(key)
        if raw is None:
            return None, FieldAvailability.unavailable(note_if_missing)
        if isinstance(raw, str) and is_masked(raw):
            return None, FieldAvailability.redacted()
        cleaned = clean_or_none(raw)
        if cleaned is None:
            return None, FieldAvailability.unavailable(note_if_missing)
        return cleaned, FieldAvailability.available(Source.JSON_LD)
    return extract


def _headline(person: dict):
    """Headline is masked on public pages.

    `disambiguatingDescription` looks like a headline but holds badge text
    ("Creator, Top Voice"), and the `headline` keys elsewhere in the page markup
    belong to the person's *posts*, not their profile. Both were checked against
    live pages and rejected, so no fallback is attempted here -- returning null
    with an explanation beats returning a confidently wrong value.
    """
    def extract():
        titles = person.get("jobTitle")
        if isinstance(titles, list) and titles:
            if all(is_masked(t) for t in titles):
                return None, FieldAvailability.redacted(
                    "jobTitle is asterisk-masked for unauthenticated requests. "
                    "No reliable public fallback exists."
                )
            first = next((clean_or_none(t) for t in titles if clean_or_none(t)), None)
            if first:
                return first, FieldAvailability.available(Source.JSON_LD)
        return None, FieldAvailability.unavailable(
            "No jobTitle in the public representation."
        )
    return extract


def _location(person: dict, part: str):
    def extract():
        address = person.get("address")
        if not isinstance(address, dict):
            return None, FieldAvailability.unavailable("No address in public data.")
        value = clean_or_none(address.get(part))
        if value is None:
            return None, FieldAvailability.unavailable(f"No {part} in public data.")
        return value, FieldAvailability.available(Source.JSON_LD)
    return extract


def _image(person: dict):
    def extract():
        image = person.get("image")
        url = clean_or_none(image.get("contentUrl")) if isinstance(image, dict) else None
        if url is None:
            return None, FieldAvailability.unavailable("No profile image in public data.")
        return url, FieldAvailability.available(Source.JSON_LD)
    return extract


def _experience(person: dict, html: str):
    """Build experience from worksFor.

    Job titles are uniformly masked, and the jobTitle array does not reliably
    align positionally with worksFor (observed 24 employers against 5 titles),
    so titles are deliberately not zipped onto entries. Company names are clean
    for the current employer and masked for most history.
    """
    def extract():
        employers = person.get("worksFor")
        if not isinstance(employers, list) or not employers:
            fallback = md.company_from_title(html)
            if fallback:
                return (
                    [Experience(company=fallback, redacted_fields=["title"])],
                    FieldAvailability.partial(
                        Source.TITLE_PARSE,
                        "Employer inferred from page title; no structured worksFor present.",
                    ),
                )
            return [], FieldAvailability.unavailable("No worksFor in public data.")

        entries: list[Experience] = []
        masked_companies = 0
        for employer in employers:
            if not isinstance(employer, dict):
                continue
            raw_name = employer.get("name")
            company = clean_or_none(raw_name)
            if company is None and raw_name is not None:
                masked_companies += 1
            entries.append(
                Experience(
                    company=company,
                    title=None,
                    location=clean_or_none(employer.get("location")),
                    company_url=clean_or_none(employer.get("url")),
                    redacted_fields=(
                        ["title"] + (["company"] if company is None else [])
                    ),
                )
            )

        note = (
            f"{len(entries)} position(s) found. Titles are redacted for all entries. "
            f"{masked_companies} of {len(entries)} company name(s) redacted."
        )
        return entries, FieldAvailability.partial(Source.JSON_LD, note)
    return extract


def _education(person: dict):
    def extract():
        schools = person.get("alumniOf")
        if schools is None:
            return [], FieldAvailability.unavailable("No alumniOf key in public data.")
        if not isinstance(schools, list) or not schools:
            return [], FieldAvailability.empty(
                "alumniOf present but empty. Cannot distinguish 'none listed' "
                "from 'withheld for unauthenticated requests'."
            )
        entries = [
            Education(
                institution=clean_or_none(s.get("name")),
                url=clean_or_none(s.get("url")),
            )
            for s in schools if isinstance(s, dict)
        ]
        kept = [e for e in entries if e.institution]
        if not kept:
            return [], FieldAvailability.redacted("All alumniOf entries are masked.")
        status = (
            FieldAvailability.available(Source.JSON_LD)
            if len(kept) == len(entries)
            else FieldAvailability.partial(
                Source.JSON_LD,
                f"{len(entries) - len(kept)} of {len(entries)} institution(s) redacted.",
            )
        )
        return kept, status
    return extract


def _languages(person: dict):
    def extract():
        langs = person.get("knowsLanguage")
        if langs is None:
            return [], FieldAvailability.unavailable("No knowsLanguage key in public data.")
        if not isinstance(langs, list) or not langs:
            return [], FieldAvailability.empty(
                "knowsLanguage present but empty. Cannot distinguish 'none listed' "
                "from 'withheld for unauthenticated requests'."
            )
        names = [
            clean_or_none(l.get("name")) if isinstance(l, dict) else clean_or_none(l)
            for l in langs
        ]
        kept = [n for n in names if n]
        if not kept:
            return [], FieldAvailability.redacted("All knowsLanguage entries are masked.")
        return kept, FieldAvailability.available(Source.JSON_LD)
    return extract


def normalize(person: dict | None, html: str, profile_url: str) -> tuple[ProfileData, dict, Coverage]:
    """Turn a Person node plus page HTML into structured data and provenance."""
    person = person or {}
    b = _Builder()

    b.field("name", _scalar(person, "name", "No name in public data."))
    b.field("headline", _headline(person))
    b.field("about", _about(person))
    b.field("location", _location(person, "addressLocality"))
    b.field("country", _location(person, "addressCountry"))
    b.field("profile_image", _image(person))
    b.field("experience", _experience(person, html))
    b.field("education", _education(person))
    b.field("languages", _languages(person))

    for field, reason in _NEVER_PUBLIC.items():
        b.values[field] = []
        b.availability[field] = FieldAvailability.unavailable(reason)

    data = ProfileData(profile_url=profile_url, **b.values)

    coverage = Coverage()
    for availability in b.availability.values():
        setattr(coverage, availability.status.value,
                getattr(coverage, availability.status.value) + 1)

    return data, b.availability, coverage

"""Response schema.

The schema is deliberately split into `data` (what we extracted) and `meta`
(what we know about the extraction). Because LinkedIn redacts fields for
unauthenticated clients, a null in `data` is ambiguous on its own -- `meta`
carries the disambiguation.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class FieldStatus(str, Enum):
    """Why a field holds the value it holds."""

    AVAILABLE = "available"        # extracted cleanly
    PARTIAL = "partial"           # some components present, others redacted
    REDACTED = "redacted"         # present but asterisk-masked by LinkedIn
    UNAVAILABLE = "unavailable"   # absent from the public representation
    EMPTY = "empty"               # key present, no entries; see `note`


class Source(str, Enum):
    """Where a value came from. Determines confidence."""

    JSON_LD = "json_ld"          # LinkedIn's own structured data -> high
    OG_META = "og_meta"          # OpenGraph tags, often composite -> medium
    TITLE_PARSE = "title_parse"  # parsed from <title> -> medium


# Confidence is derived from source rather than hand-assigned, so it always
# reflects how the value was actually obtained.
_CONFIDENCE = {
    Source.JSON_LD: "high",
    Source.OG_META: "medium",
    Source.TITLE_PARSE: "medium",
}


class FieldAvailability(BaseModel):
    status: FieldStatus
    source: Optional[Source] = None
    confidence: Optional[str] = None
    note: Optional[str] = None

    @classmethod
    def available(cls, source: Source) -> "FieldAvailability":
        return cls(status=FieldStatus.AVAILABLE, source=source,
                   confidence=_CONFIDENCE[source])

    @classmethod
    def partial(cls, source: Source, note: str) -> "FieldAvailability":
        return cls(status=FieldStatus.PARTIAL, source=source,
                   confidence=_CONFIDENCE[source], note=note)

    @classmethod
    def redacted(cls, note: str = "Asterisk-masked by LinkedIn for unauthenticated requests.") -> "FieldAvailability":
        return cls(status=FieldStatus.REDACTED, source=Source.JSON_LD, note=note)

    @classmethod
    def unavailable(cls, note: str) -> "FieldAvailability":
        return cls(status=FieldStatus.UNAVAILABLE, note=note)

    @classmethod
    def empty(cls, note: str) -> "FieldAvailability":
        return cls(status=FieldStatus.EMPTY, source=Source.JSON_LD, note=note)


class Experience(BaseModel):
    company: Optional[str] = None
    title: Optional[str] = None
    location: Optional[str] = None
    company_url: Optional[str] = None
    redacted_fields: list[str] = Field(default_factory=list)


class Education(BaseModel):
    institution: Optional[str] = None
    url: Optional[str] = None


class ProfileData(BaseModel):
    profile_url: str
    name: Optional[str] = None
    headline: Optional[str] = None
    about: Optional[str] = None
    location: Optional[str] = None
    country: Optional[str] = None
    profile_image: Optional[str] = None
    experience: list[Experience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)


class Coverage(BaseModel):
    available: int = 0
    partial: int = 0
    redacted: int = 0
    unavailable: int = 0
    empty: int = 0


class RetrievalSource(str, Enum):
    """Whether the page came from LinkedIn now, or from a stored capture."""

    LIVE = "live"
    SAMPLE = "sample"


class Meta(BaseModel):
    cached: bool
    source: RetrievalSource = RetrievalSource.LIVE
    captured_at: Optional[str] = None
    fetched_at: str
    source_url: str
    coverage: Coverage
    field_availability: dict[str, FieldAvailability]


class ProfileResponse(BaseModel):
    data: ProfileData
    meta: Meta


class ErrorResponse(BaseModel):
    error: str
    detail: str

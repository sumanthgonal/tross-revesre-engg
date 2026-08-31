"""The availability report is the API's signature feature; it must stay coherent."""
from app.extractors.jsonld import extract_graph, find_person
from app.models.schema import FieldStatus, ProfileData
from app.normalizers.profile import normalize

REPORTED_FIELDS = {
    "name", "headline", "about", "location", "country", "profile_image",
    "experience", "education", "languages", "skills", "certifications",
}


def run(html):
    return normalize(find_person(extract_graph(html)), html, "https://www.linkedin.com/in/x")


def test_every_data_field_has_an_availability_entry(rich_profile):
    _, av, _ = run(rich_profile)
    assert REPORTED_FIELDS.issubset(av.keys())


def test_coverage_counts_match_the_report(rich_profile, gates_profile, no_education_profile):
    for html in (rich_profile, gates_profile, no_education_profile):
        _, av, cov = run(html)
        totals = cov.model_dump()
        assert sum(totals.values()) == len(av)
        for status in FieldStatus:
            expected = sum(1 for a in av.values() if a.status is status)
            assert totals[status.value] == expected


def test_available_fields_always_carry_source_and_confidence(rich_profile):
    _, av, _ = run(rich_profile)
    for name, a in av.items():
        if a.status in (FieldStatus.AVAILABLE, FieldStatus.PARTIAL):
            assert a.source is not None, name
            assert a.confidence in ("high", "medium"), name


def test_confidence_is_derived_from_source(rich_profile):
    _, av, _ = run(rich_profile)
    for a in av.values():
        if a.source and a.source.value == "json_ld" and a.confidence:
            assert a.confidence == "high"
        if a.source and a.source.value in ("og_meta", "title_parse") and a.confidence:
            assert a.confidence == "medium"


def test_unavailable_and_empty_always_explain_themselves(rich_profile, no_education_profile):
    for html in (rich_profile, no_education_profile):
        _, av, _ = run(html)
        for name, a in av.items():
            if a.status in (FieldStatus.UNAVAILABLE, FieldStatus.EMPTY, FieldStatus.REDACTED):
                assert a.note, f"{name} gives no reason"


def test_null_value_is_never_reported_as_available(rich_profile):
    data, av, _ = run(rich_profile)
    dumped = ProfileData.model_validate(data).model_dump()
    for name, a in av.items():
        if a.status is FieldStatus.AVAILABLE:
            value = dumped.get(name)
            assert value not in (None, [], ""), f"{name} marked available but empty"

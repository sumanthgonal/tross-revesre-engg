"""Normalisation tested against real captured pages.

Fixtures are live captures rather than hand-written HTML: a fabricated page
would test the parser against our own assumptions about LinkedIn's output
instead of against LinkedIn's actual output.
"""
from app.extractors.jsonld import extract_graph, find_person
from app.models.schema import FieldStatus
from app.normalizers.profile import normalize


def run(html: str):
    return normalize(find_person(extract_graph(html)), html, "https://www.linkedin.com/in/x")


def test_extracts_clean_scalar_fields(rich_profile):
    data, av, _ = run(rich_profile)
    assert data.name == "Satya Nadella"
    assert data.location == "Redmond, Washington, United States"
    assert data.country == "US"
    assert data.profile_image.startswith("https://media.licdn.com/")
    assert av["name"].status is FieldStatus.AVAILABLE
    assert av["name"].confidence == "high"


def test_headline_reported_redacted_never_asterisks(rich_profile):
    data, av, _ = run(rich_profile)
    assert data.headline is None
    assert av["headline"].status is FieldStatus.REDACTED
    assert "masked" in av["headline"].note.lower()


def test_about_flagged_partial_when_truncated(rich_profile):
    data, av, _ = run(rich_profile)
    assert data.about
    assert av["about"].status is FieldStatus.PARTIAL
    assert "truncated" in av["about"].note.lower()


def test_experience_keeps_current_employer_and_marks_redactions(rich_profile):
    data, av, _ = run(rich_profile)
    assert data.experience[0].company == "Microsoft"
    assert data.experience[0].company_url.endswith("/company/microsoft")
    # Titles are masked for every entry on the public page.
    assert all(e.title is None for e in data.experience)
    assert all("title" in e.redacted_fields for e in data.experience)
    assert av["experience"].status is FieldStatus.PARTIAL


def test_no_asterisks_survive_into_output(rich_profile, gates_profile, no_education_profile):
    for html in (rich_profile, gates_profile, no_education_profile):
        data, _, _ = run(html)
        blob = data.model_dump_json()
        assert "***" not in blob


def test_education_extracted_when_present(rich_profile):
    data, av, _ = run(rich_profile)
    assert data.education[0].institution.startswith("The University of Chicago")
    assert av["education"].status in (FieldStatus.AVAILABLE, FieldStatus.PARTIAL)


def test_empty_education_is_empty_not_unavailable(no_education_profile):
    """An empty alumniOf must not be reported as 'this person has no education'."""
    data, av, _ = run(no_education_profile)
    assert data.education == []
    assert av["education"].status is FieldStatus.EMPTY
    assert "cannot distinguish" in av["education"].note.lower()


def test_never_public_fields_marked_unavailable_not_empty(rich_profile):
    _, av, _ = run(rich_profile)
    for field in ("skills", "certifications"):
        assert av[field].status is FieldStatus.UNAVAILABLE
        assert "authenticated session" in av[field].note


def test_missing_person_degrades_every_field(rich_profile):
    data, av, cov = normalize(None, "", "https://www.linkedin.com/in/x")
    assert data.name is None
    assert cov.available == 0
    assert all(a.status is not FieldStatus.AVAILABLE for a in av.values())

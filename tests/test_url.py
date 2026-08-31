import pytest

from app.utils.linkedin_url import InvalidProfileURL, parse_profile_url


@pytest.mark.parametrize(
    "raw,vanity",
    [
        ("https://www.linkedin.com/in/satyanadella", "satyanadella"),
        ("https://www.linkedin.com/in/satyanadella/", "satyanadella"),
        ("linkedin.com/in/foo", "foo"),
        ("www.linkedin.com/in/foo", "foo"),
        ("https://in.linkedin.com/in/bar", "bar"),
        ("https://uk.linkedin.com/in/bar?trk=public", "bar"),
        ("https://www.linkedin.com/pub/legacy", "legacy"),
        ("HTTPS://WWW.LINKEDIN.COM/IN/Caps", "Caps"),
    ],
)
def test_accepts_real_world_url_shapes(raw, vanity):
    assert parse_profile_url(raw)[0] == vanity


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "https://example.com/in/x",
        "https://linkedin.com.evil.com/in/x",
        "https://www.linkedin.com/company/microsoft",
        "https://www.linkedin.com/in/",
        "https://www.linkedin.com/",
    ],
)
def test_rejects_non_profile_urls(raw):
    with pytest.raises(InvalidProfileURL):
        parse_profile_url(raw)


def test_canonicalises_to_www_in_form():
    _, url = parse_profile_url("https://in.linkedin.com/in/bar?trk=x")
    assert url == "https://www.linkedin.com/in/bar"

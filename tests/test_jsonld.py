from app.extractors.jsonld import extract_graph, find_person


def test_extracts_person_from_real_page(rich_profile):
    person = find_person(extract_graph(rich_profile))
    assert person is not None
    assert person["name"] == "Satya Nadella"


def test_malformed_block_is_skipped_not_fatal():
    html = (
        '<script type="application/ld+json">{ broken json </script>'
        '<script type="application/ld+json">{"@type":"Person","name":"Real"}</script>'
    )
    assert find_person(extract_graph(html))["name"] == "Real"


def test_no_jsonld_returns_no_person():
    assert find_person(extract_graph("<html><body>nothing</body></html>")) is None


def test_handles_type_as_list():
    html = '<script type="application/ld+json">{"@type":["Person","Thing"],"name":"L"}</script>'
    assert find_person(extract_graph(html))["name"] == "L"


def test_empty_html_does_not_raise():
    assert extract_graph("") == []
    assert find_person([]) is None

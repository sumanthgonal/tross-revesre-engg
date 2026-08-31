"""Endpoint behaviour. No test in this file touches the network."""
import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.cache import cache
from app.services.fetcher import (
    ProfileNotFound,
    ProfileNotPublic,
    RateLimited,
    UpstreamUnavailable,
)

URL = "https://www.linkedin.com/in/satyanadella"


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def stub_fetch(monkeypatch):
    """Replace the network call with a fixture-backed stub."""
    def install(html="", error=None, counter=None):
        async def fake(url):
            if counter is not None:
                counter.append(url)
                await asyncio.sleep(0.05)  # widen the window for coalescing
            if error:
                raise error
            return html
        monkeypatch.setattr("app.api.profile.fetch_profile_html", fake)
    return install


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_successful_profile_response_shape(client, stub_fetch, rich_profile):
    stub_fetch(html=rich_profile)
    body = client.get("/v1/profile", params={"url": URL}).json()
    assert body["data"]["name"] == "Satya Nadella"
    assert body["meta"]["cached"] is False
    assert body["meta"]["source_url"] == URL
    assert body["meta"]["field_availability"]["headline"]["status"] == "redacted"
    assert sum(body["meta"]["coverage"].values()) == len(body["meta"]["field_availability"])


def test_second_request_is_served_from_cache(client, stub_fetch, rich_profile):
    stub_fetch(html=rich_profile)
    assert client.get("/v1/profile", params={"url": URL}).json()["meta"]["cached"] is False
    # A differently-formatted URL for the same person must hit the same entry.
    second = client.get("/v1/profile", params={"url": "linkedin.com/in/satyanadella/"})
    assert second.json()["meta"]["cached"] is True


def test_invalid_url_returns_400(client):
    body = client.get("/v1/profile", params={"url": "https://example.com/in/x"}).json()
    assert body["error"] == "invalid_url"


def test_page_without_profile_data_returns_422(client, stub_fetch):
    stub_fetch(html="<html><body>interstitial</body></html>")
    response = client.get("/v1/profile", params={"url": URL})
    assert response.status_code == 422
    assert response.json()["error"] == "no_public_data"


@pytest.mark.parametrize(
    "error,status,code",
    [
        (ProfileNotFound("gone"), 404, "profile_not_found"),
        (RateLimited("slow down"), 429, "rate_limited"),
        (ProfileNotPublic("auth-walled"), 403, "profile_not_public"),
        (UpstreamUnavailable("boom"), 502, "upstream_unavailable"),
    ],
)
def test_upstream_failures_map_to_typed_errors(client, stub_fetch, error, status, code):
    stub_fetch(error=error)
    response = client.get("/v1/profile", params={"url": URL})
    assert response.status_code == status
    assert response.json()["error"] == code


def test_failures_are_not_cached(client, stub_fetch, rich_profile):
    stub_fetch(error=UpstreamUnavailable("transient"))
    assert client.get("/v1/profile", params={"url": URL}).status_code == 502
    stub_fetch(html=rich_profile)
    assert client.get("/v1/profile", params={"url": URL}).status_code == 200


@pytest.mark.asyncio
async def test_concurrent_requests_coalesce_into_one_fetch(monkeypatch, rich_profile):
    """Ten simultaneous requests for one profile must cause one upstream call."""
    calls = []

    async def fake(url):
        calls.append(url)
        await asyncio.sleep(0.05)
        return rich_profile

    monkeypatch.setattr("app.api.profile.fetch_profile_html", fake)
    cache.clear()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        responses = await asyncio.gather(
            *(ac.get("/v1/profile", params={"url": URL}) for _ in range(10))
        )

    assert all(r.status_code == 200 for r in responses)
    assert len(calls) == 1, f"expected 1 upstream fetch, got {len(calls)}"


class TestSampleMode:
    """Stored captures must never masquerade as live results."""

    def test_sample_mode_serves_capture_through_real_pipeline(self, client):
        body = client.get(
            "/v1/profile", params={"url": URL.replace("satyanadella", "williamhgates"),
                                   "source": "sample"}
        ).json()
        assert body["data"]["name"] == "Bill Gates"
        assert body["meta"]["source"] == "sample"
        assert body["meta"]["captured_at"]
        # The full availability report is produced for samples too.
        assert body["meta"]["field_availability"]["headline"]["status"] == "redacted"

    def test_live_mode_is_the_default(self, client, stub_fetch, rich_profile):
        stub_fetch(html=rich_profile)
        body = client.get("/v1/profile", params={"url": URL}).json()
        assert body["meta"]["source"] == "live"
        assert body["meta"]["captured_at"] is None

    def test_failed_live_fetch_does_not_fall_back_to_sample(self, client, stub_fetch):
        """The whole point: a blocked live fetch must surface as an error."""
        stub_fetch(error=RateLimited("blocked"))
        response = client.get(
            "/v1/profile",
            params={"url": URL.replace("satyanadella", "williamhgates")},
        )
        assert response.status_code == 429
        assert response.json()["error"] == "rate_limited"

    def test_unknown_sample_returns_404_listing_what_is_held(self, client):
        response = client.get(
            "/v1/profile",
            params={"url": "https://www.linkedin.com/in/nobody", "source": "sample"},
        )
        assert response.status_code == 404
        assert response.json()["error"] == "sample_not_found"
        assert "williamhgates" in response.json()["detail"]

    def test_sample_and_live_use_separate_cache_entries(self, client, stub_fetch, rich_profile):
        url = URL.replace("satyanadella", "williamhgates")
        assert client.get("/v1/profile", params={"url": url, "source": "sample"}).json()["meta"]["cached"] is False
        stub_fetch(html=rich_profile)
        live = client.get("/v1/profile", params={"url": url}).json()
        assert live["meta"]["cached"] is False
        assert live["meta"]["source"] == "live"

import json
import urllib.request
from datetime import datetime
from typing import Any
from unittest.mock import MagicMock

from runalytics.adapters.strava_api_client import StravaApiClient
from runalytics.adapters.strava_auth import StravaAuth


class _FakeResponse:
    def __init__(self, payload: object) -> None:
        self._body = json.dumps(payload).encode()

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def _client_with(
    monkeypatch: Any, page_one: list[dict[str, object]]
) -> tuple[StravaApiClient, list[str]]:
    """Wire a client whose urlopen serves `page_one`, recording every fetched URL."""
    auth = MagicMock(spec=StravaAuth)
    auth.access_token.return_value = "tok"
    streams = {"time": {"data": [0, 1]}}
    seen: list[str] = []

    def fake_urlopen(request: urllib.request.Request) -> _FakeResponse:
        url = request.full_url
        seen.append(url)
        if "athlete/activities" in url:
            return _FakeResponse(page_one if "page=1" in url else [])
        if "streams" in url:
            return _FakeResponse(streams)
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return StravaApiClient(auth), seen


def test_fetch_activities_returns_all_types_not_only_runs(monkeypatch: Any) -> None:
    page_one: list[dict[str, object]] = [
        {"id": 1, "sport_type": "Run", "start_date": "2026-06-17T10:00:00Z"},
        {"id": 2, "sport_type": "WeightTraining", "start_date": "2026-06-16T10:00:00Z"},
        {"id": 3, "sport_type": "Ride", "start_date": "2026-06-15T10:00:00Z"},
    ]
    client, _ = _client_with(monkeypatch, page_one)

    activities = client.fetch_activities(None)

    assert {a.external_id for a in activities} == {"1", "2", "3"}


def test_fetch_activities_fetches_streams_for_runs(monkeypatch: Any) -> None:
    page_one: list[dict[str, object]] = [
        {"id": 1, "sport_type": "Run", "start_date": "2026-06-17T10:00:00Z"},
    ]
    client, seen = _client_with(monkeypatch, page_one)

    activities = client.fetch_activities(None)

    assert any("streams" in url for url in seen)
    assert '"streams"' in activities[0].raw_json


def test_fetch_activities_skips_streams_for_non_cardio(monkeypatch: Any) -> None:
    page_one: list[dict[str, object]] = [
        {"id": 2, "sport_type": "WeightTraining", "start_date": "2026-06-16T10:00:00Z"},
        {"id": 4, "sport_type": "Yoga", "start_date": "2026-06-14T10:00:00Z"},
    ]
    client, seen = _client_with(monkeypatch, page_one)

    activities = client.fetch_activities(None)

    assert not any("streams" in url for url in seen)  # no per-activity streams call
    assert {a.external_id for a in activities} == {"2", "4"}  # still bundled


def test_fetch_activities_classifies_per_item_within_mixed_page(monkeypatch: Any) -> None:
    page_one: list[dict[str, object]] = [
        {"id": 1, "sport_type": "Run", "start_date": "2026-06-17T10:00:00Z"},
        {"id": 2, "sport_type": "WeightTraining", "start_date": "2026-06-16T10:00:00Z"},
    ]
    client, seen = _client_with(monkeypatch, page_one)

    client.fetch_activities(None)

    stream_calls = [url for url in seen if "streams" in url]
    assert len(stream_calls) == 1  # only the run triggered a streams fetch
    assert "activities/1/streams" in stream_calls[0]


def test_fetch_activities_respects_since_pagination(monkeypatch: Any) -> None:
    page_one: list[dict[str, object]] = [
        {"id": 1, "sport_type": "Run", "start_date": "2026-06-17T10:00:00Z"},
    ]
    client, seen = _client_with(monkeypatch, page_one)

    client.fetch_activities(datetime(2026, 6, 1))

    activity_urls = [url for url in seen if "athlete/activities" in url]
    assert any("after=" in url for url in activity_urls)

import json
import urllib.request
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


def test_fetch_run_activities_filters_non_runs_and_bundles_streams(monkeypatch: Any) -> None:
    auth = MagicMock(spec=StravaAuth)
    auth.access_token.return_value = "tok"

    page_one = [
        {"id": 1, "type": "Run", "start_date": "2026-06-17T10:00:00Z"},
        {"id": 2, "type": "Ride", "start_date": "2026-06-16T10:00:00Z"},
    ]
    streams = {"time": {"data": [0, 1]}}

    def fake_urlopen(request: urllib.request.Request) -> _FakeResponse:
        url = request.full_url
        if "athlete/activities" in url:
            return _FakeResponse(page_one if "page=1" in url else [])
        if "streams" in url:
            return _FakeResponse(streams)
        raise AssertionError(f"unexpected URL: {url}")

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    activities = StravaApiClient(auth).fetch_run_activities(None)

    assert [a.external_id for a in activities] == ["1"]  # Ride filtered out
    assert "streams" in activities[0].raw_json

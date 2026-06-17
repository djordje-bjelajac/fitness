"""Strava REST adapter (https://www.strava.com/api/v3).

Endpoints used:
  - GET /athlete/activities         — paged activity summaries
  - GET /activities/{id}/streams    — per-second streams (keyed by type)

Only running activities are returned; each is bundled with its streams into a
single JSON payload carried opaquely by `RemoteActivity`. Units are Strava's
own (m, m/s, s); cadence is left raw here and normalised in the mapper.
"""

import datetime as dt
import json
import urllib.error
import urllib.parse
import urllib.request

from runalytics.adapters.strava_auth import StravaAuth
from runalytics.domain.exceptions import StravaApiError, StravaAuthError
from runalytics.domain.models import RemoteActivity
from runalytics.domain.ports.remote_activity_source import RemoteActivitySource

_DEFAULT_BASE_URL = "https://www.strava.com"
_PER_PAGE = 200
_STREAM_KEYS = "time,latlng,distance,altitude,velocity_smooth,heartrate,cadence,watts"


def parse_strava_datetime(value: str) -> dt.datetime:
    """Parse a Strava ISO-8601 UTC timestamp into a naive-UTC datetime."""
    return dt.datetime.fromisoformat(value.replace("Z", ""))


class StravaApiClient(RemoteActivitySource):
    """Fetches the athlete's runs and their streams from the Strava API."""

    def __init__(self, auth: StravaAuth, base_url: str = _DEFAULT_BASE_URL) -> None:
        self._auth = auth
        self._base_url = base_url

    def fetch_run_activities(self, since: dt.datetime | None) -> list[RemoteActivity]:
        token = self._auth.access_token()
        after = int(since.replace(tzinfo=dt.UTC).timestamp()) if since is not None else None

        activities: list[RemoteActivity] = []
        page = 1
        while True:
            params: dict[str, str] = {"per_page": str(_PER_PAGE), "page": str(page)}
            if after is not None:
                params["after"] = str(after)
            batch = self._get(token, "/api/v3/athlete/activities", params)
            if not isinstance(batch, list) or not batch:
                break
            for summary in batch:
                if not isinstance(summary, dict) or not self._is_run(summary):
                    continue
                activities.append(self._fetch_one(token, summary))
            page += 1
        return activities

    @staticmethod
    def _is_run(summary: dict[str, object]) -> bool:
        return summary.get("type") == "Run" or summary.get("sport_type") == "Run"

    def _fetch_one(self, token: str, summary: dict[str, object]) -> RemoteActivity:
        activity_id = summary.get("id")
        start_date = summary.get("start_date")
        if not isinstance(activity_id, int) or not isinstance(start_date, str):
            raise StravaApiError("Strava activity missing id or start_date.")
        streams = self._get(
            token,
            f"/api/v3/activities/{activity_id}/streams",
            {"keys": _STREAM_KEYS, "key_by_type": "true"},
        )
        bundle = {"activity": summary, "streams": streams}
        return RemoteActivity(
            external_id=str(activity_id),
            start_time=parse_strava_datetime(start_date),
            raw_json=json.dumps(bundle),
        )

    def _get(self, token: str, path: str, params: dict[str, str]) -> object:
        url = f"{self._base_url}{path}?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(request) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise StravaAuthError("Strava authorization rejected (401).") from e
            if e.code == 429:
                raise StravaApiError("Strava rate limit reached (429).") from e
            raise StravaApiError(f"Strava API error ({e.code}).") from e
        except (urllib.error.URLError, json.JSONDecodeError, ValueError) as e:
            raise StravaApiError(f"Strava API request failed: {e}") from e

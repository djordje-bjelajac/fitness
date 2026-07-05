"""Strava REST adapter (https://www.strava.com/api/v3).

Endpoints used:
  - GET /athlete/activities         — paged activity summaries
  - GET /activities/{id}/streams    — per-second streams (keyed by type)

Activities of all types are returned; each is bundled with its streams into a
single JSON payload carried opaquely by `RemoteActivity`. Streams are fetched
only for cardio types (see `strava_activity_type.is_cardio`) — strength/mobility
sessions carry no meaningful stream, so the call is skipped. Units are Strava's
own (m, m/s, s); cadence is left raw here and normalised in the mapper.
"""

import datetime as dt
import json
import urllib.error
import urllib.parse
import urllib.request

from runalytics.adapters import strava_activity_type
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
    """Fetches the athlete's activities and their streams from the Strava API."""

    def __init__(self, auth: StravaAuth, base_url: str = _DEFAULT_BASE_URL) -> None:
        self._auth = auth
        self._base_url = base_url

    def fetch_activities(self, since: dt.datetime | None) -> list[RemoteActivity]:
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
                if not isinstance(summary, dict):
                    continue
                activities.append(self._fetch_one(token, summary))
            page += 1
        return activities

    def _fetch_one(self, token: str, summary: dict[str, object]) -> RemoteActivity:
        activity_id = summary.get("id")
        start_date = summary.get("start_date")
        if not isinstance(activity_id, int) or not isinstance(start_date, str):
            raise StravaApiError("Strava activity missing id or start_date.")
        # Only cardio activities carry meaningful per-second streams; skipping the
        # per-activity streams call for the rest bounds API usage (429 mitigation).
        activity_type = strava_activity_type.classify(
            summary.get("sport_type"), summary.get("type")
        )
        streams: object = {}
        if strava_activity_type.is_cardio(activity_type):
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

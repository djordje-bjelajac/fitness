"""Filesystem store of imported activities as ``<external_id>.json``.

Dedup is by filename (external id); writes are atomic (temp file + replace) so a
partial import never corrupts the store.
"""

import datetime as dt
import json
from pathlib import Path

from runalytics.adapters.strava_api_client import parse_strava_datetime
from runalytics.domain.ports.activity_store import ActivityStore


class JsonActivityStore(ActivityStore):
    """Persists raw activity payloads in a directory of JSON files."""

    def __init__(self, store_dir: Path) -> None:
        self._store_dir = store_dir

    def save(self, external_id: str, raw_json: str) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        target = self._store_dir / f"{external_id}.json"
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(raw_json)
        tmp.replace(target)

    def existing_ids(self) -> set[str]:
        if not self._store_dir.exists():
            return set()
        return {path.stem for path in self._store_dir.glob("*.json")}

    def latest_start_time(self) -> dt.datetime | None:
        latest: dt.datetime | None = None
        if not self._store_dir.exists():
            return None
        for path in self._store_dir.glob("*.json"):
            start = self._start_time(path)
            if start is not None and (latest is None or start > latest):
                latest = start
        return latest

    @staticmethod
    def _start_time(path: Path) -> dt.datetime | None:
        try:
            data: object = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            return None
        if isinstance(data, dict):
            activity = data.get("activity")
            if isinstance(activity, dict):
                start_date = activity.get("start_date")
                if isinstance(start_date, str):
                    return parse_strava_datetime(start_date)
        return None

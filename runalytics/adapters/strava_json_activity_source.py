"""ActivitySource that reads the local JSON store of imported Strava activities."""

import json
from pathlib import Path

from runalytics.adapters import strava_activity_type, strava_mapper
from runalytics.domain.exceptions import ActivityLoadError
from runalytics.domain.models import ActivityType, Run
from runalytics.domain.ports.activity_source import ActivitySource


class StravaJsonActivitySource(ActivitySource):
    """Reads `<store_dir>/*.json` and maps each **run** to a `Run`.

    The store is a multi-sport archive; run analytics consume runs only, so
    non-run payloads (strength, mobility, …) are classified and skipped here.
    """

    def __init__(self, store_dir: Path) -> None:
        self._store_dir = store_dir

    def load(self) -> list[Run]:
        if not self._store_dir.exists():
            return []
        runs: list[Run] = []
        for path in sorted(self._store_dir.glob("*.json")):
            try:
                raw = path.read_text()
                if self._activity_type(raw) is not ActivityType.RUN:
                    continue
                runs.append(strava_mapper.to_run(raw))
            except (OSError, ValueError) as e:
                raise ActivityLoadError(f"Failed to read {path}: {e}") from e
        return sorted(runs, key=lambda r: r.start_time)

    @staticmethod
    def _activity_type(raw_json: str) -> ActivityType:
        bundle: object = json.loads(raw_json)
        activity = bundle.get("activity") if isinstance(bundle, dict) else None
        if not isinstance(activity, dict):
            return ActivityType.OTHER
        return strava_activity_type.classify(activity.get("sport_type"), activity.get("type"))

"""ActivitySource that reads the local JSON store of imported Strava activities."""

from pathlib import Path

from runalytics.adapters import strava_mapper
from runalytics.domain.exceptions import ActivityLoadError
from runalytics.domain.models import Run
from runalytics.domain.ports.activity_source import ActivitySource


class StravaJsonActivitySource(ActivitySource):
    """Reads `<store_dir>/*.json` and maps each to a `Run`."""

    def __init__(self, store_dir: Path) -> None:
        self._store_dir = store_dir

    def load(self) -> list[Run]:
        if not self._store_dir.exists():
            return []
        runs: list[Run] = []
        for path in sorted(self._store_dir.glob("*.json")):
            try:
                runs.append(strava_mapper.to_run(path.read_text()))
            except (OSError, ValueError) as e:
                raise ActivityLoadError(f"Failed to read {path}: {e}") from e
        return sorted(runs, key=lambda r: r.start_time)

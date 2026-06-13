"""In-memory ActivitySource for tests and development without FIT files."""

from runalytics.domain.models import Run
from runalytics.domain.ports.activity_source import ActivitySource


class FakeActivitySource(ActivitySource):
    """ActivitySource that returns a fixed list of runs."""

    def __init__(self, runs: list[Run] | None = None) -> None:
        self._runs = runs or []

    def load(self) -> list[Run]:
        return sorted(self._runs, key=lambda r: r.start_time)

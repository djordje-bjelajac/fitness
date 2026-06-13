from datetime import datetime

from runalytics.adapters.fake_activity_source import FakeActivitySource
from runalytics.domain.models import Run, RunId


def _run(source: str, start: datetime) -> Run:
    return Run(
        id=RunId(),
        source=source,
        start_time=start,
        distance_km=5.0,
        duration_seconds=1800.0,
        avg_pace_min_km=6.0,
        avg_heart_rate=None,
        max_heart_rate=None,
        avg_power=None,
        elevation_gain_m=0.0,
        calories=None,
        track=[],
    )


def test_load_empty_source_returns_empty_list() -> None:
    assert FakeActivitySource().load() == []


def test_load_returns_runs_sorted_oldest_first() -> None:
    later = _run("b.fit", datetime(2026, 2, 1))
    earlier = _run("a.fit", datetime(2026, 1, 1))

    runs = FakeActivitySource([later, earlier]).load()

    assert [r.source for r in runs] == ["a.fit", "b.fit"]

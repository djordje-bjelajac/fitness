from datetime import datetime, timedelta
from unittest.mock import MagicMock

import pytest

from runalytics.domain.exceptions import NoActivitiesError
from runalytics.domain.models import Run, RunId, TrackPoint
from runalytics.domain.ports.activity_source import ActivitySource
from runalytics.services.recommendation_service import RecommendationService


def _run(start: datetime, distance_km: float, pace_min_km: float) -> Run:
    speed_mps = 1000.0 / (pace_min_km * 60.0)
    track = [
        TrackPoint(
            timestamp=start + timedelta(seconds=i),
            distance_m=speed_mps * i,
            speed_mps=speed_mps,
            heart_rate=None,
            power=None,
            altitude_m=None,
            latitude=None,
            longitude=None,
        )
        for i in range(60)
    ]
    return Run(
        id=RunId(),
        source="t.fit",
        start_time=start,
        distance_km=distance_km,
        duration_seconds=distance_km * pace_min_km * 60.0,
        avg_pace_min_km=pace_min_km,
        avg_heart_rate=None,
        max_heart_rate=None,
        avg_power=None,
        elevation_gain_m=0.0,
        calories=None,
        track=track,
    )


def test_list_runs_delegates_to_source() -> None:
    source = MagicMock(spec=ActivitySource)
    runs = [_run(datetime(2026, 1, 1), 5.0, 6.0)]
    source.load.return_value = runs

    service = RecommendationService(source)

    assert service.list_runs() == runs
    source.load.assert_called_once_with()


def test_recommend_raises_when_no_runs() -> None:
    source = MagicMock(spec=ActivitySource)
    source.load.return_value = []

    service = RecommendationService(source)

    with pytest.raises(NoActivitiesError):
        service.recommend()


def test_recommend_returns_recommendations_from_history() -> None:
    base = datetime(2026, 1, 1)
    source = MagicMock(spec=ActivitySource)
    source.load.return_value = [
        _run(base, 5.0, 6.0),
        _run(base + timedelta(days=7), 7.0, 6.0),
    ]

    rec = RecommendationService(source).recommend()

    assert rec.run_count == 2
    assert rec.longest_km == 7.0
    assert rec.pace_bands is not None

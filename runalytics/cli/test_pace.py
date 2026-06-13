from datetime import datetime, timedelta

from click.testing import CliRunner

from runalytics.adapters.fake_activity_source import FakeActivitySource
from runalytics.bootstrap import App
from runalytics.cli.pace import pace
from runalytics.domain.models import Run, RunId, TrackPoint
from runalytics.services.recommendation_service import RecommendationService


def _run(start: datetime, distance_km: float, pace_min_km: float, hr: float | None) -> Run:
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
        avg_heart_rate=hr,
        max_heart_rate=None,
        avg_power=None,
        elevation_gain_m=0.0,
        calories=None,
        track=track,
    )


def _app() -> App:
    base = datetime(2026, 1, 1)
    source = FakeActivitySource(
        [_run(base, 6.0, 6.0, 150.0), _run(base + timedelta(days=7), 7.0, 6.2, 152.0)]
    )
    return App(activity_source=source, recommendation_service=RecommendationService(source))


def test_pace_renders_plan_and_finish_time() -> None:
    result = CliRunner().invoke(pace, ["5"], obj=_app())

    assert result.exit_code == 0
    assert "pace plan" in result.output
    assert "/km" in result.output
    assert "finish" in result.output


def test_pace_effort_option_titles_the_plan() -> None:
    result = CliRunner().invoke(pace, ["5", "--effort", "tempo"], obj=_app())

    assert result.exit_code == 0
    assert "Tempo pace plan" in result.output


def test_pace_invalid_distance_exits_nonzero() -> None:
    result = CliRunner().invoke(pace, ["0"], obj=_app())

    assert result.exit_code != 0
    assert "Error" in result.output

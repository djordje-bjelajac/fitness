from datetime import datetime, timedelta

from runalytics.domain import analysis
from runalytics.domain.models import Run, RunId, TrackPoint


def _run_at_speed(
    start: datetime, distance_km: float, pace_min_km: float, points: int = 60
) -> Run:
    """A run whose every track point moves at a constant speed for `pace`."""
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
        for i in range(points)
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


def test_pace_bands_anchor_easy_slower_than_steady() -> None:
    base = datetime(2026, 1, 1)
    runs = [_run_at_speed(base, 5.0, 6.0)]

    bands = analysis.pace_bands(runs)

    assert bands is not None
    # steady ~ the constant 6:00 pace; easy is bounded offsets slower than steady
    assert round(bands.steady, 2) == 6.0
    assert bands.easy_min == bands.steady + analysis.EASY_OFFSET_LOW_MIN_KM
    assert bands.easy_max == bands.steady + analysis.EASY_OFFSET_HIGH_MIN_KM
    assert bands.tempo <= bands.steady


def test_pace_bands_robust_to_one_slow_walking_run() -> None:
    base = datetime(2026, 1, 1)
    fast = [_run_at_speed(base, 6.0, 6.0, points=600)]
    # A short slow/walking run must not drag the easy band toward walking pace.
    slow = [_run_at_speed(base + timedelta(days=1), 1.0, 11.0, points=30)]

    bands = analysis.pace_bands(fast + slow)

    assert bands is not None
    assert bands.easy_max < 9.0  # not pulled out to walking


def test_pace_bands_returns_none_without_movement() -> None:
    base = datetime(2026, 1, 1)
    run = Run(
        id=RunId(),
        source="t.fit",
        start_time=base,
        distance_km=0.0,
        duration_seconds=0.0,
        avg_pace_min_km=None,
        avg_heart_rate=None,
        max_heart_rate=None,
        avg_power=None,
        elevation_gain_m=0.0,
        calories=None,
        track=[],
    )
    assert analysis.pace_bands([run]) is None


def test_weekly_volume_averages_over_span() -> None:
    base = datetime(2026, 1, 1)
    runs = [
        _run_at_speed(base, 5.0, 6.0),
        _run_at_speed(base + timedelta(days=7), 5.0, 6.0),
    ]
    # 10 km over a 7-day span = ~10 km/week
    assert round(analysis.weekly_volume_km(runs), 2) == 10.0


def test_pace_trend_negative_when_getting_faster() -> None:
    base = datetime(2026, 1, 1)
    runs = [
        _run_at_speed(base, 5.0, 7.0),
        _run_at_speed(base + timedelta(days=7), 5.0, 6.5),
        _run_at_speed(base + timedelta(days=14), 5.0, 6.0),
    ]
    trend = analysis.pace_trend(runs)
    assert trend is not None
    assert trend < 0  # pace decreasing over time = faster


def test_pace_trend_none_with_fewer_than_three_runs() -> None:
    base = datetime(2026, 1, 1)
    runs = [_run_at_speed(base, 5.0, 6.0), _run_at_speed(base + timedelta(days=7), 5.0, 6.0)]
    assert analysis.pace_trend(runs) is None


def test_recommend_applies_progression_rules() -> None:
    base = datetime(2026, 1, 1)
    runs = [
        _run_at_speed(base, 5.0, 6.0),
        _run_at_speed(base + timedelta(days=7), 8.0, 6.0),
    ]
    rec = analysis.recommend(runs)

    assert rec.run_count == 2
    assert rec.longest_km == 8.0
    assert round(rec.long_run_target_km, 2) == round(8.0 * analysis.LONG_RUN_PROGRESSION, 2)
    assert round(rec.weekly_target_km, 2) == round(
        rec.weekly_volume_km * analysis.VOLUME_PROGRESSION, 2
    )

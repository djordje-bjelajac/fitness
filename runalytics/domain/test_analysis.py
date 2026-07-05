from datetime import datetime, timedelta

import pytest

from runalytics.domain import analysis
from runalytics.domain.exceptions import NoActivitiesError
from runalytics.domain.models import Effort, PacePlan, Run, RunId, TrackPoint


def _run_at_speed(
    start: datetime,
    distance_km: float,
    pace_min_km: float,
    points: int = 60,
    avg_heart_rate: float | None = None,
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
        avg_heart_rate=avg_heart_rate,
        max_heart_rate=None,
        avg_power=None,
        elevation_gain_m=0.0,
        calories=None,
        track=track,
    )


def _weighted_mean_pace(plan: PacePlan) -> float:
    total = sum(s.distance_km for s in plan.splits)
    return sum(s.pace_min_km * s.distance_km for s in plan.splits) / total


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


def test_plan_pace_even_split_holds_target_every_km() -> None:
    runs = [_run_at_speed(datetime(2026, 1, 1), 5.0, 6.0)]

    plan = analysis.plan_pace(runs, 5.0, Effort.EASY, split_pct=0.0)

    assert len(plan.splits) == 5
    assert all(round(s.pace_min_km, 9) == round(plan.target_pace_min_km, 9) for s in plan.splits)
    assert round(plan.total_seconds, 6) == round(plan.target_pace_min_km * 5.0 * 60.0, 6)


def test_plan_pace_riegel_scales_slower_for_longer_distance() -> None:
    runs = [_run_at_speed(datetime(2026, 1, 1), 5.0, 6.0)]

    short = analysis.plan_pace(runs, 3.0, Effort.EASY, split_pct=0.0)
    long = analysis.plan_pace(runs, 10.0, Effort.EASY, split_pct=0.0)

    assert short.target_pace_min_km < long.target_pace_min_km


def test_plan_pace_negative_split_starts_slower_ends_faster() -> None:
    runs = [_run_at_speed(datetime(2026, 1, 1), 5.0, 6.0)]

    plan = analysis.plan_pace(runs, 5.0, Effort.EASY, split_pct=4.0)

    assert plan.splits[0].pace_min_km > plan.splits[-1].pace_min_km
    # The distance-weighted mean still equals the target pace.
    assert round(_weighted_mean_pace(plan), 9) == round(plan.target_pace_min_km, 9)


def test_plan_pace_fractional_distance_has_partial_final_segment() -> None:
    runs = [_run_at_speed(datetime(2026, 1, 1), 5.0, 6.0)]

    plan = analysis.plan_pace(runs, 7.5, Effort.EASY, split_pct=2.0)

    assert len(plan.splits) == 8
    assert round(plan.splits[-1].distance_km, 6) == 0.5
    cumulatives = [s.cumulative_seconds for s in plan.splits]
    assert cumulatives == sorted(cumulatives)
    assert round(plan.total_seconds, 6) == round(plan.splits[-1].cumulative_seconds, 6)


def test_plan_pace_effort_changes_target_pace() -> None:
    runs = [_run_at_speed(datetime(2026, 1, 1), 5.0, 6.0)]

    easy = analysis.plan_pace(runs, 5.0, Effort.EASY, split_pct=0.0)
    tempo = analysis.plan_pace(runs, 5.0, Effort.TEMPO, split_pct=0.0)

    assert easy.target_pace_min_km > tempo.target_pace_min_km


def test_plan_pace_hr_target_from_nearest_band() -> None:
    # A run averaging 6:00 classifies to the steady band (its nearest pace).
    runs = [_run_at_speed(datetime(2026, 1, 1), 5.0, 6.0, avg_heart_rate=150.0)]

    steady = analysis.plan_pace(runs, 5.0, Effort.STEADY)
    easy = analysis.plan_pace(runs, 5.0, Effort.EASY)

    assert steady.hr_target == 150.0
    assert easy.hr_target is None


def test_recent_runs_filters_to_window_and_none_returns_all() -> None:
    base = datetime(2026, 1, 1)
    runs = [
        _run_at_speed(base, 20.0, 6.0),
        _run_at_speed(base + timedelta(weeks=18), 5.0, 6.0),
        _run_at_speed(base + timedelta(weeks=20), 5.0, 6.0),
    ]

    recent = analysis.recent_runs(runs, 8)

    assert [r.distance_km for r in recent] == [5.0, 5.0]  # the 20 km run is excluded
    assert analysis.recent_runs(runs, None) == runs


def test_recommend_windows_volume_and_longest_to_recent() -> None:
    base = datetime(2026, 1, 1)
    runs = [
        _run_at_speed(base, 20.0, 6.0),  # old long run, outside the window
        _run_at_speed(base + timedelta(weeks=18), 5.0, 6.0),
        _run_at_speed(base + timedelta(weeks=20), 5.0, 6.0),
    ]

    rec = analysis.recommend(runs, window_weeks=8)

    assert rec.run_count == 3
    assert rec.windowed_run_count == 2
    assert rec.window_weeks == 8
    assert rec.longest_km == 5.0  # 20 km run excluded from the target


def test_recommend_all_time_includes_old_runs() -> None:
    base = datetime(2026, 1, 1)
    runs = [
        _run_at_speed(base, 20.0, 6.0),
        _run_at_speed(base + timedelta(weeks=20), 5.0, 6.0),
    ]

    rec = analysis.recommend(runs, window_weeks=None)

    assert rec.windowed_run_count == 2
    assert rec.window_weeks is None
    assert rec.longest_km == 20.0


def test_plan_pace_uses_only_recent_runs_for_bands() -> None:
    base = datetime(2026, 1, 1)
    runs = [
        _run_at_speed(base, 5.0, 9.0),  # old and slow
        _run_at_speed(base + timedelta(weeks=20), 5.0, 5.0),  # recent and fast
    ]

    windowed = analysis.plan_pace(runs, 5.0, Effort.STEADY, split_pct=0.0, window_weeks=8)
    all_time = analysis.plan_pace(runs, 5.0, Effort.STEADY, split_pct=0.0, window_weeks=None)

    assert windowed.target_pace_min_km < all_time.target_pace_min_km


def test_plan_pace_raises_without_usable_pace_data() -> None:
    run = Run(
        id=RunId(),
        source="t.fit",
        start_time=datetime(2026, 1, 1),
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
    with pytest.raises(NoActivitiesError):
        analysis.plan_pace([run], 5.0, Effort.EASY)

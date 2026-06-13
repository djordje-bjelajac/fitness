"""Domain analysis: turn run history into recommendations.

Pure functions over domain models — no I/O, no external libraries. Everything
is derived from the athlete's *own* runs, so guidance reflects their current
fitness rather than generic training tables.
"""

import math

from runalytics.domain import units
from runalytics.domain.models import PaceBands, Run, RunRecommendations

# Plausible running-pace window (min/km), used to discard GPS noise, stops, and
# signal dropouts when pooling the per-second stream.
PACE_FLOOR_MIN_KM = 2.5
PACE_CEILING_MIN_KM = 12.0

# Conservative progressions (the ~10% rule) off recent training load.
VOLUME_PROGRESSION = 1.1
LONG_RUN_PROGRESSION = 1.1

# Easy pace sits this much slower than the median moving pace.
EASY_OFFSET_LOW_MIN_KM = 0.5
EASY_OFFSET_HIGH_MIN_KM = 1.0


def _quantile(sorted_values: list[float], q: float) -> float:
    """Linear-interpolation quantile of an already-sorted, non-empty list."""
    if len(sorted_values) == 1:
        return sorted_values[0]
    pos = (len(sorted_values) - 1) * q
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_values[lo]
    frac = pos - lo
    return sorted_values[lo] * (1 - frac) + sorted_values[hi] * frac


def pooled_moving_paces(runs: list[Run]) -> list[float]:
    """Per-second paces (min/km) across all runs, filtered to a running range."""
    paces: list[float] = []
    for run in runs:
        for point in run.track:
            pace = units.pace_from_speed_mps(point.speed_mps)
            if pace is not None and PACE_FLOOR_MIN_KM <= pace <= PACE_CEILING_MIN_KM:
                paces.append(pace)
    return paces


def pace_bands(runs: list[Run]) -> PaceBands | None:
    """Derive easy/steady/tempo pace zones from pooled moving pace.

    Anchored on the median moving pace, which is robust to the long slow tail
    of stops and uphill walking that pollutes high percentiles. Easy and tempo
    are bounded offsets from that anchor, so one slow hilly run cannot push the
    "easy" zone out to walking pace.
    """
    paces = sorted(pooled_moving_paces(runs))
    if not paces:
        return None
    steady = _quantile(paces, 0.50)
    tempo = _quantile(paces, 0.20)  # the quick end already sustained
    return PaceBands(
        easy_min=steady + EASY_OFFSET_LOW_MIN_KM,
        easy_max=steady + EASY_OFFSET_HIGH_MIN_KM,
        steady=steady,
        tempo=tempo,
    )


def weekly_volume_km(runs: list[Run]) -> float:
    """Average km per week across the span of the history."""
    if not runs:
        return 0.0
    span_days = (runs[-1].start_time - runs[0].start_time).days
    weeks = max(span_days / 7.0, 1.0)
    return sum(r.distance_km for r in runs) / weeks


def pace_trend(runs: list[Run]) -> float | None:
    """Slope of average pace (min/km) per week. Negative means getting faster.

    Returns None below three dated runs, where a trend is not yet meaningful.
    """
    points = [
        ((r.start_time - runs[0].start_time).days / 7.0, r.avg_pace_min_km)
        for r in runs
        if r.avg_pace_min_km is not None
    ]
    if len(points) < 3:
        return None
    xs = [p[0] for p in points]
    ys = [p[1] for p in points if p[1] is not None]
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    variance = sum((x - mean_x) ** 2 for x in xs)
    if variance == 0:
        return None
    covariance = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    return covariance / variance


def recommend(runs: list[Run]) -> RunRecommendations:
    """Build the full set of data-driven recommendations from run history."""
    volume = weekly_volume_km(runs)
    longest = max((r.distance_km for r in runs), default=0.0)
    typical = sum(r.distance_km for r in runs) / len(runs) if runs else 0.0
    return RunRecommendations(
        run_count=len(runs),
        weekly_volume_km=volume,
        weekly_target_km=volume * VOLUME_PROGRESSION,
        longest_km=longest,
        long_run_target_km=longest * LONG_RUN_PROGRESSION,
        typical_run_km=typical,
        pace_bands=pace_bands(runs),
        trend_min_km_per_week=pace_trend(runs),
    )

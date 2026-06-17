"""Domain analysis: turn run history into recommendations.

Pure functions over domain models — no I/O, no external libraries. Everything
is derived from the athlete's *own* runs, so guidance reflects their current
fitness rather than generic training tables.
"""

import math
from datetime import timedelta

from runalytics.domain import units
from runalytics.domain.exceptions import NoActivitiesError
from runalytics.domain.models import (
    Effort,
    KilometerSplit,
    PaceBands,
    PacePlan,
    Run,
    RunRecommendations,
    TrackPoint,
    TrackSummary,
)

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

# Riegel endurance model: T2 = T1 * (d2/d1)^1.06. In pace terms (pace = T/d),
# pace2 = pace1 * (d2/d1)^(1.06 - 1).
RIEGEL_EXPONENT = 1.06

# Default negative-split spread, as a percentage of target pace.
DEFAULT_SPLIT_PCT = 2.0

# Recommendations reflect recent fitness: metrics are computed over this many
# weeks back from the most recent run. None means use the entire history.
DEFAULT_WINDOW_WEEKS = 8


def recent_runs(runs: list[Run], window_weeks: int | None) -> list[Run]:
    """Runs within `window_weeks` of the most recent run (all if None).

    Anchored on the latest run rather than wall-clock now, so the window is
    deterministic and still meaningful after a break in training.
    """
    if window_weeks is None or not runs:
        return list(runs)
    cutoff = runs[-1].start_time - timedelta(weeks=window_weeks)
    return [run for run in runs if run.start_time >= cutoff]


def summarize_track(track: list[TrackPoint], distance_m: float, duration_s: float) -> TrackSummary:
    """Pure stream aggregation: avg pace, avg/max HR, avg power, elevation gain.

    Each field is None (or 0.0 for elevation) when the underlying data is absent,
    consistent with the sparse-data handling elsewhere in the domain.
    """
    heart_rates = [p.heart_rate for p in track if p.heart_rate is not None]
    powers = [p.power for p in track if p.power is not None]

    elevation_gain = 0.0
    altitudes = [p.altitude_m for p in track if p.altitude_m is not None]
    for previous, current in zip(altitudes, altitudes[1:]):
        if current > previous:
            elevation_gain += current - previous

    return TrackSummary(
        avg_pace_min_km=units.pace_from_distance_time(distance_m, duration_s),
        avg_heart_rate=sum(heart_rates) / len(heart_rates) if heart_rates else None,
        max_heart_rate=float(max(heart_rates)) if heart_rates else None,
        avg_power=sum(powers) / len(powers) if powers else None,
        elevation_gain_m=elevation_gain,
    )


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


def recommend(
    runs: list[Run], window_weeks: int | None = DEFAULT_WINDOW_WEEKS
) -> RunRecommendations:
    """Build data-driven recommendations from runs within the recency window."""
    windowed = recent_runs(runs, window_weeks)
    volume = weekly_volume_km(windowed)
    longest = max((r.distance_km for r in windowed), default=0.0)
    typical = sum(r.distance_km for r in windowed) / len(windowed) if windowed else 0.0
    return RunRecommendations(
        run_count=len(runs),
        windowed_run_count=len(windowed),
        window_weeks=window_weeks,
        weekly_volume_km=volume,
        weekly_target_km=volume * VOLUME_PROGRESSION,
        longest_km=longest,
        long_run_target_km=longest * LONG_RUN_PROGRESSION,
        typical_run_km=typical,
        pace_bands=pace_bands(windowed),
        trend_min_km_per_week=pace_trend(windowed),
    )


def _band_pace(bands: PaceBands, effort: Effort) -> float:
    """Representative pace (min/km) for an effort level from the pace bands."""
    if effort is Effort.EASY:
        return (bands.easy_min + bands.easy_max) / 2.0
    if effort is Effort.STEADY:
        return bands.steady
    return bands.tempo


def _segment_lengths(distance_km: float) -> list[float]:
    """Whole-km segments plus a final partial segment for fractional distance."""
    whole = int(distance_km)
    segments = [1.0] * whole
    remainder = distance_km - whole
    if remainder > 1e-9:
        segments.append(remainder)
    return segments


def _hr_target(runs: list[Run], bands: PaceBands, effort: Effort) -> float | None:
    """Average heart rate of runs whose pace falls nearest the chosen band.

    Each run is classified to the effort band closest to its average pace;
    the target is the mean recorded heart rate of runs in the chosen band.
    Returns None when no such run carries heart-rate data.
    """
    band_paces = {e: _band_pace(bands, e) for e in Effort}
    heart_rates: list[float] = []
    for run in runs:
        pace = run.avg_pace_min_km
        heart_rate = run.avg_heart_rate
        if pace is None or heart_rate is None:
            continue
        nearest = min(band_paces, key=lambda e: abs(pace - band_paces[e]))
        if nearest is effort:
            heart_rates.append(heart_rate)
    if not heart_rates:
        return None
    return sum(heart_rates) / len(heart_rates)


def plan_pace(
    runs: list[Run],
    distance_km: float,
    effort: Effort,
    split_pct: float = DEFAULT_SPLIT_PCT,
    window_weeks: int | None = DEFAULT_WINDOW_WEEKS,
) -> PacePlan:
    """Build a per-km pace plan for `distance_km` at the given effort.

    Uses runs within the recency window so the plan reflects current fitness.
    Anchors on the effort's pace band at the athlete's average run distance,
    scales to the requested distance with the Riegel endurance model, then
    distributes a negative split: a linear ramp from `+split_pct%` slower on the
    first metre to `-split_pct%` faster on the last, whose distance-weighted mean
    equals the target pace (`split_pct=0` yields an even pace).
    """
    runs = recent_runs(runs, window_weeks)
    bands = pace_bands(runs)
    if bands is None:
        raise NoActivitiesError("No usable pace data to plan from.")

    avg_distance = sum(r.distance_km for r in runs) / len(runs)
    anchor = _band_pace(bands, effort)
    target = anchor * (distance_km / avg_distance) ** (RIEGEL_EXPONENT - 1.0)

    spread = split_pct / 100.0
    splits: list[KilometerSplit] = []
    covered = 0.0
    cumulative_seconds = 0.0
    for index, segment_km in enumerate(_segment_lengths(distance_km), start=1):
        center_fraction = (covered + segment_km / 2.0) / distance_km
        pace = target * (1.0 + spread * (1.0 - 2.0 * center_fraction))
        covered += segment_km
        cumulative_seconds += pace * segment_km * 60.0
        splits.append(
            KilometerSplit(
                index=index,
                distance_km=segment_km,
                pace_min_km=pace,
                cumulative_seconds=cumulative_seconds,
            )
        )

    return PacePlan(
        effort=effort,
        distance_km=distance_km,
        target_pace_min_km=target,
        split_pct=split_pct,
        total_seconds=cumulative_seconds,
        hr_target=_hr_target(runs, bands, effort),
        splits=splits,
    )

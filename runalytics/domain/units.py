"""Running-domain unit calculations.

FIT records SI units (m, m/s, s); running is reasoned about in km and min/km.
These are pure domain conversions — string formatting for display lives in the
CLI presentation layer, not here.
"""


def pace_from_speed_mps(speed_mps: float | None) -> float | None:
    """Pace in min/km from a speed in m/s. None when not moving."""
    if speed_mps is None or speed_mps <= 0:
        return None
    return (1000.0 / speed_mps) / 60.0


def pace_from_distance_time(distance_m: float, seconds: float) -> float | None:
    """Average pace in min/km from a distance (m) and elapsed time (s)."""
    if distance_m <= 0 or seconds <= 0:
        return None
    return (seconds / (distance_m / 1000.0)) / 60.0

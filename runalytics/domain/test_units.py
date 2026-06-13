from runalytics.domain import units


def test_pace_from_speed_at_10kmh_is_6_min_km() -> None:
    # 10 km/h = 2.7778 m/s -> 6:00 /km
    pace = units.pace_from_speed_mps(10_000 / 3600)
    assert pace is not None
    assert round(pace, 6) == 6.0


def test_pace_from_speed_when_not_moving_returns_none() -> None:
    assert units.pace_from_speed_mps(0) is None
    assert units.pace_from_speed_mps(-1) is None
    assert units.pace_from_speed_mps(None) is None


def test_pace_from_distance_time_5km_in_25min_is_5_min_km() -> None:
    assert units.pace_from_distance_time(5000, 1500) == 5.0


def test_pace_from_distance_time_rejects_nonpositive() -> None:
    assert units.pace_from_distance_time(0, 1500) is None
    assert units.pace_from_distance_time(5000, 0) is None

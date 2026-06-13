from pathlib import Path

import pytest

from runalytics.adapters.fit_activity_source import FitActivitySource

# Adapter tests run against the real committed FIT files (real implementation,
# no mocking of fitparse). Skip cleanly if the data directory is absent.
DATA_DIR = Path(__file__).resolve().parents[2] / "data"
pytestmark = pytest.mark.skipif(
    not list(DATA_DIR.glob("*_run.fit")), reason="no FIT data files present"
)


def test_load_returns_a_run_per_fit_file() -> None:
    expected = len(list(DATA_DIR.glob("*_run.fit")))

    runs = FitActivitySource(DATA_DIR).load()

    assert len(runs) == expected


def test_runs_are_sorted_oldest_first() -> None:
    runs = FitActivitySource(DATA_DIR).load()
    starts = [r.start_time for r in runs]
    assert starts == sorted(starts)


def test_loaded_run_has_sane_summary_values() -> None:
    run = FitActivitySource(DATA_DIR).load()[0]

    assert run.distance_km > 0
    assert run.duration_seconds > 0
    assert run.avg_pace_min_km is not None and 2.0 < run.avg_pace_min_km < 15.0
    assert run.track  # has a per-second stream
    assert run.elevation_gain_m >= 0


def test_track_points_carry_speed_and_gps() -> None:
    run = FitActivitySource(DATA_DIR).load()[0]
    moving = [p for p in run.track if p.speed_mps]

    assert moving, "expected at least some moving track points"
    with_gps = [p for p in run.track if p.latitude is not None and p.longitude is not None]
    assert with_gps
    # GPS converted from semicircles to plausible decimal degrees
    assert all(-90 <= p.latitude <= 90 for p in with_gps)  # type: ignore[operator]
    assert all(-180 <= p.longitude <= 180 for p in with_gps)  # type: ignore[operator]

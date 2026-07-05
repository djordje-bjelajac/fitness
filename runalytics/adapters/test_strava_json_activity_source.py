import json
from pathlib import Path

from runalytics.adapters.strava_json_activity_source import StravaJsonActivitySource


def _run_bundle(activity_id: int, start_date: str, sport_type: str = "Run") -> str:
    return json.dumps(
        {
            "activity": {
                "id": activity_id,
                "type": sport_type,
                "sport_type": sport_type,
                "start_date": start_date,
                "distance": 1000.0,
                "moving_time": 300,
            },
            "streams": {"time": {"data": [0, 1, 2]}},
        }
    )


def _non_run_bundle(activity_id: int, start_date: str, sport_type: str) -> str:
    # A strength/yoga session: no distance/latlng/velocity streams.
    return json.dumps(
        {
            "activity": {
                "id": activity_id,
                "type": sport_type,
                "sport_type": sport_type,
                "start_date": start_date,
            },
            "streams": {},
        }
    )


def _write(store: Path, name: str, payload: str) -> None:
    (store / name).write_text(payload)


def test_load_returns_only_run_activities_from_mixed_store(tmp_path: Path) -> None:
    _write(tmp_path, "1.json", _run_bundle(1, "2026-06-17T10:00:00Z"))
    _write(tmp_path, "2.json", _non_run_bundle(2, "2026-06-18T10:00:00Z", "WeightTraining"))

    runs = StravaJsonActivitySource(tmp_path).load()

    assert [r.source for r in runs] == ["strava:1"]


def test_load_ignores_strength_payload_without_error(tmp_path: Path) -> None:
    _write(tmp_path, "1.json", _non_run_bundle(1, "2026-06-18T10:00:00Z", "WeightTraining"))

    runs = StravaJsonActivitySource(tmp_path).load()

    assert runs == []


def test_load_preserves_start_time_ordering_with_mixed_types(tmp_path: Path) -> None:
    _write(tmp_path, "later.json", _run_bundle(3, "2026-06-20T10:00:00Z"))
    _write(tmp_path, "yoga.json", _non_run_bundle(2, "2026-06-19T10:00:00Z", "Yoga"))
    _write(tmp_path, "earlier.json", _run_bundle(1, "2026-06-18T10:00:00Z"))

    runs = StravaJsonActivitySource(tmp_path).load()

    assert [r.source for r in runs] == ["strava:1", "strava:3"]


def test_load_run_only_store_unchanged(tmp_path: Path) -> None:
    _write(tmp_path, "1.json", _run_bundle(1, "2026-06-17T10:00:00Z"))
    _write(tmp_path, "2.json", _run_bundle(2, "2026-06-18T10:00:00Z"))

    runs = StravaJsonActivitySource(tmp_path).load()

    assert [r.source for r in runs] == ["strava:1", "strava:2"]


def test_load_missing_directory_returns_empty(tmp_path: Path) -> None:
    runs = StravaJsonActivitySource(tmp_path / "nope").load()

    assert runs == []

import json
from datetime import datetime

from runalytics.adapters import strava_mapper


def _bundle() -> str:
    return json.dumps(
        {
            "activity": {
                "id": 99,
                "type": "Run",
                "start_date": "2026-06-17T15:55:00Z",
                "distance": 1000.0,
                "moving_time": 300,
                "elapsed_time": 320,
                "calories": 80,
            },
            "streams": {
                "time": {"data": [0, 1, 2]},
                "latlng": {"data": [[45.0, 19.0], [45.1, 19.1], [45.2, 19.2]]},
                "distance": {"data": [0, 3, 6]},
                "altitude": {"data": [100, 101, 100]},
                "velocity_smooth": {"data": [0.0, 3.0, 3.0]},
                "heartrate": {"data": [120, 130, 140]},
                "cadence": {"data": [80, 82, 84]},
                "watts": {"data": [150, 160, 170]},
            },
        }
    )


def test_to_run_maps_summary_and_track() -> None:
    run = strava_mapper.to_run(_bundle())

    assert run.source == "strava:99"
    assert run.distance_km == 1.0
    assert run.duration_seconds == 300
    assert run.avg_pace_min_km == 5.0  # 1000 m in 300 s
    assert run.avg_heart_rate == 130
    assert run.max_heart_rate == 140
    assert run.elevation_gain_m == 1.0  # 100->101 only
    assert len(run.track) == 3
    assert run.track[0].timestamp == datetime(2026, 6, 17, 15, 55, 0)
    assert run.track[0].latitude == 45.0
    assert run.track[0].longitude == 19.0


def test_to_run_doubles_per_leg_cadence() -> None:
    run = strava_mapper.to_run(_bundle())
    assert run.track[1].cadence == 164  # 82 per-leg -> 164 steps/min


def test_to_run_without_streams_yields_empty_track() -> None:
    payload = json.dumps(
        {
            "activity": {
                "id": 1,
                "start_date": "2026-01-01T00:00:00Z",
                "distance": 0,
                "elapsed_time": 0,
            }
        }
    )
    run = strava_mapper.to_run(payload)

    assert run.track == []
    assert run.avg_pace_min_km is None
    assert run.avg_heart_rate is None

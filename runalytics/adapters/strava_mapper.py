"""Pure mapping of a bundled Strava activity+streams JSON payload to a `Run`.

The bundle shape is ``{"activity": <summary>, "streams": <key_by_type streams>}``
as produced by `StravaApiClient`. No I/O happens here. Quirks handled:
  - `latlng` stream is decimal degrees (no semicircle conversion, unlike FIT)
  - `cadence` is per-leg and is doubled to full steps per minute
  - timestamps are start_date + the per-record `time` offset (naive UTC)
"""

import datetime as dt
import json

from runalytics.adapters.strava_api_client import parse_strava_datetime
from runalytics.domain.analysis import summarize_track
from runalytics.domain.models import Run, RunId, TrackPoint


def _as_float(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _as_int(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    return None


def _stream(streams: object, key: str) -> list[object]:
    if isinstance(streams, dict):
        channel = streams.get(key)
        if isinstance(channel, dict):
            data = channel.get("data")
            if isinstance(data, list):
                return data
    return []


def _at(values: list[object], index: int) -> object:
    return values[index] if index < len(values) else None


def to_run(raw_json: str) -> Run:
    """Map one bundled Strava JSON payload into a domain `Run`."""
    bundle: object = json.loads(raw_json)
    activity = bundle.get("activity") if isinstance(bundle, dict) else None
    streams = bundle.get("streams") if isinstance(bundle, dict) else None
    if not isinstance(activity, dict):
        raise ValueError("Strava payload missing 'activity'.")

    activity_id = activity.get("id")
    start_date = activity.get("start_date")
    if not isinstance(start_date, str):
        raise ValueError("Strava activity missing 'start_date'.")
    start_time = parse_strava_datetime(start_date)

    distance_m = _as_float(activity.get("distance")) or 0.0
    duration_s = (
        _as_float(activity.get("moving_time")) or _as_float(activity.get("elapsed_time")) or 0.0
    )

    times = _stream(streams, "time")
    latlng = _stream(streams, "latlng")
    distances = _stream(streams, "distance")
    altitudes = _stream(streams, "altitude")
    speeds = _stream(streams, "velocity_smooth")
    heart_rates = _stream(streams, "heartrate")
    cadences = _stream(streams, "cadence")
    watts = _stream(streams, "watts")

    track: list[TrackPoint] = []
    for i in range(len(times)):
        offset = _as_float(_at(times, i)) or 0.0
        cadence_raw = _as_int(_at(cadences, i))
        lat, lon = _latlng_pair(_at(latlng, i))
        track.append(
            TrackPoint(
                timestamp=start_time + dt.timedelta(seconds=offset),
                distance_m=_as_float(_at(distances, i)),
                speed_mps=_as_float(_at(speeds, i)),
                heart_rate=_as_int(_at(heart_rates, i)),
                power=_as_int(_at(watts, i)),
                altitude_m=_as_float(_at(altitudes, i)),
                latitude=lat,
                longitude=lon,
                cadence=cadence_raw * 2 if cadence_raw is not None else None,
            )
        )

    summary = summarize_track(track, distance_m, duration_s)
    return Run(
        id=RunId(),
        source=f"strava:{activity_id}",
        start_time=start_time,
        distance_km=distance_m / 1000.0,
        duration_seconds=duration_s,
        avg_pace_min_km=summary.avg_pace_min_km,
        avg_heart_rate=summary.avg_heart_rate,
        max_heart_rate=summary.max_heart_rate,
        avg_power=summary.avg_power,
        elevation_gain_m=summary.elevation_gain_m,
        calories=_as_float(activity.get("calories")),
        track=track,
    )


def _latlng_pair(value: object) -> tuple[float | None, float | None]:
    if isinstance(value, list) and len(value) == 2:
        return _as_float(value[0]), _as_float(value[1])
    return None, None

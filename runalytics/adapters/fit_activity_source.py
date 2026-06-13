"""Load runs from a directory of Strava-exported FIT files.

A FIT file holds one `session` message (totals) and a stream of per-second
`record` messages. Strava's iOS export populates speed, distance, power, GPS
and altitude densely, but heart rate only sparsely (~20% of records), so
heart-rate aggregates are computed defensively.
"""

from datetime import datetime
from pathlib import Path

import fitparse

from runalytics.domain import units
from runalytics.domain.exceptions import ActivityLoadError
from runalytics.domain.models import Run, RunId, TrackPoint
from runalytics.domain.ports.activity_source import ActivitySource

# FIT stores GPS coordinates as semicircles.
_SEMICIRCLE_TO_DEGREES = 180.0 / 2**31


def _as_float(value: object) -> float | None:
    """Coerce a FIT field value to float, ignoring booleans and non-numerics."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


class FitActivitySource(ActivitySource):
    """ActivitySource backed by `*_run.fit` files in a directory."""

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir

    def load(self) -> list[Run]:
        runs = [self._load_file(path) for path in sorted(self._data_dir.glob("*_run.fit"))]
        return sorted(runs, key=lambda r: r.start_time)

    def _load_file(self, path: Path) -> Run:
        try:
            session = self._read_session(path)
            track = self._read_track(path)
        except Exception as e:
            raise ActivityLoadError(f"Failed to read {path}: {e}") from e

        start_time = session.get("start_time")
        if not isinstance(start_time, datetime):
            raise ActivityLoadError(f"{path} has no start time")

        distance_m = _as_float(session.get("total_distance")) or self._max_distance(track)
        duration_s = (
            _as_float(session.get("total_timer_time"))
            or _as_float(session.get("total_elapsed_time"))
            or 0.0
        )
        heart_rates = [p.heart_rate for p in track if p.heart_rate is not None]
        powers = [p.power for p in track if p.power is not None]

        return Run(
            id=RunId(),
            source=path.name,
            start_time=start_time,
            distance_km=distance_m / 1000.0,
            duration_seconds=duration_s,
            avg_pace_min_km=units.pace_from_distance_time(distance_m, duration_s),
            avg_heart_rate=sum(heart_rates) / len(heart_rates) if heart_rates else None,
            max_heart_rate=float(max(heart_rates)) if heart_rates else None,
            avg_power=sum(powers) / len(powers) if powers else None,
            elevation_gain_m=self._elevation_gain(track),
            calories=_as_float(session.get("total_calories")),
            track=track,
        )

    def _read_session(self, path: Path) -> dict[str, object]:
        # fitparse messages are a one-shot generator, so each pass reopens the file.
        fit = fitparse.FitFile(str(path))
        for message in fit.get_messages("session"):
            return {field.name: field.value for field in message}
        return {}

    def _read_track(self, path: Path) -> list[TrackPoint]:
        fit = fitparse.FitFile(str(path))
        points: list[TrackPoint] = []
        for message in fit.get_messages("record"):
            values = {field.name: field.value for field in message}
            points.append(
                TrackPoint(
                    timestamp=values["timestamp"],
                    distance_m=values.get("distance"),
                    speed_mps=values.get("enhanced_speed") or values.get("speed"),
                    heart_rate=values.get("heart_rate"),
                    power=values.get("power"),
                    altitude_m=values.get("enhanced_altitude") or values.get("altitude"),
                    latitude=self._to_degrees(values.get("position_lat")),
                    longitude=self._to_degrees(values.get("position_long")),
                )
            )
        return points

    @staticmethod
    def _to_degrees(semicircles: object) -> float | None:
        if not isinstance(semicircles, int):
            return None
        return semicircles * _SEMICIRCLE_TO_DEGREES

    @staticmethod
    def _max_distance(track: list[TrackPoint]) -> float:
        distances = [p.distance_m for p in track if p.distance_m is not None]
        return max(distances) if distances else 0.0

    @staticmethod
    def _elevation_gain(track: list[TrackPoint]) -> float:
        altitudes = [p.altitude_m for p in track if p.altitude_m is not None]
        gain = 0.0
        for previous, current in zip(altitudes, altitudes[1:]):
            if current > previous:
                gain += current - previous
        return gain

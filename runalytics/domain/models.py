from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from uuid import uuid4


class Effort(Enum):
    """Training effort level, mapped to the athlete's own pace bands."""

    EASY = "easy"
    STEADY = "steady"
    TEMPO = "tempo"


class ActivityType(Enum):
    """Provider-agnostic classification of a recorded training session.

    The shared vocabulary for the multi-sport archive: the import side stores
    every type, while the run analytics read side filters to `RUN`. `OTHER` is
    the mandatory catch-all for unrecognised provider types.
    """

    RUN = "run"
    STRENGTH = "strength"
    FUNCTIONAL = "functional"
    MOBILITY = "mobility"
    OTHER = "other"


@dataclass(frozen=True)
class RunId:
    """Value object - generates UUID on construction."""

    value: str = field(default_factory=lambda: str(uuid4()))


@dataclass(frozen=True)
class TrackPoint:
    """A single per-second sample recorded during a run.

    Distances are meters, speed is m/s, altitude is meters, coordinates are
    decimal degrees. Fields are optional because Strava's FIT export populates
    them unevenly (heart rate in particular is sparse).
    """

    timestamp: datetime
    distance_m: float | None
    speed_mps: float | None
    heart_rate: int | None
    power: int | None
    altitude_m: float | None
    latitude: float | None
    longitude: float | None
    cadence: int | None = None  # full steps per minute (Strava reports per-leg)


@dataclass
class Run:
    """A single completed run: session summary plus its per-second stream.

    Summary scalars are populated by the adapter from the FIT `session`
    message (and stream-derived aggregates). Pace is min/km, distance km.
    """

    id: RunId
    source: str
    start_time: datetime
    distance_km: float
    duration_seconds: float
    avg_pace_min_km: float | None
    avg_heart_rate: float | None
    max_heart_rate: float | None
    avg_power: float | None
    elevation_gain_m: float
    calories: float | None
    track: list[TrackPoint] = field(default_factory=list, repr=False)


@dataclass(frozen=True)
class PaceBands:
    """Training pace zones (min/km) derived from an athlete's own runs."""

    easy_min: float
    easy_max: float
    steady: float
    tempo: float


@dataclass(frozen=True)
class RunRecommendations:
    """A data-driven plan for upcoming runs, derived from run history.

    Metrics are computed over a recency window (`window_weeks`) so they reflect
    current fitness; `run_count` is the full history, `windowed_run_count` the
    subset actually analyzed.
    """

    run_count: int
    windowed_run_count: int
    window_weeks: int | None
    weekly_volume_km: float
    weekly_target_km: float
    longest_km: float
    long_run_target_km: float
    typical_run_km: float
    pace_bands: PaceBands | None
    trend_min_km_per_week: float | None


@dataclass(frozen=True)
class KilometerSplit:
    """One segment of a pace plan. The final segment may be shorter than 1 km."""

    index: int
    distance_km: float
    pace_min_km: float
    cumulative_seconds: float


@dataclass(frozen=True)
class TrackSummary:
    """Stream-derived aggregates for a run, computed by domain analysis."""

    avg_pace_min_km: float | None
    avg_heart_rate: float | None
    max_heart_rate: float | None
    avg_power: float | None
    elevation_gain_m: float


@dataclass(frozen=True)
class RemoteActivity:
    """A provider-agnostic carrier of one fetched activity.

    `raw_json` is the opaque provider payload as a string, so the command side
    can move an activity from fetch to storage without parsing provider shapes.
    """

    external_id: str
    start_time: datetime
    raw_json: str


@dataclass(frozen=True)
class ImportResult:
    """Acknowledgement of an import command, for CLI reporting."""

    fetched: int
    imported: int
    skipped: int


@dataclass(frozen=True)
class PacePlan:
    """A per-kilometer pace plan for a target distance at a chosen effort."""

    effort: Effort
    distance_km: float
    target_pace_min_km: float
    split_pct: float
    total_seconds: float
    hr_target: float | None
    splits: list[KilometerSplit]

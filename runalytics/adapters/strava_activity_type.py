"""Pure mapping of Strava's activity vocabulary onto the domain `ActivityType`.

This is the *only* place Strava's `sport_type`/`type` string labels are known —
the domain stays free of provider vocabulary. `classify` is total: an unknown or
absent label resolves to `ActivityType.OTHER` and never raises.
"""

from runalytics.domain.models import ActivityType

# Strava `sport_type` (authoritative) / `type` labels → domain ActivityType.
# Strava has no dedicated HYROX label; functional formats (HYROX/CrossFit/HIIT/
# generic Workout) collapse onto FUNCTIONAL until later stages need finer grain.
# Pilates → mobility and PhysicalTherapy → strength reflect how they are trained
# here (both carry a coarse type="Workout" that must not win — see `classify`).
_STRAVA_TO_ACTIVITY_TYPE: dict[str, ActivityType] = {
    "Run": ActivityType.RUN,
    "TrailRun": ActivityType.RUN,
    "VirtualRun": ActivityType.RUN,
    "WeightTraining": ActivityType.STRENGTH,
    "PhysicalTherapy": ActivityType.STRENGTH,
    "Workout": ActivityType.FUNCTIONAL,
    "Crossfit": ActivityType.FUNCTIONAL,
    "HighIntensityIntervalTraining": ActivityType.FUNCTIONAL,
    "Yoga": ActivityType.MOBILITY,
    "Pilates": ActivityType.MOBILITY,
}

# Types whose per-second streams are worth fetching. Stage 1: runs only.
_CARDIO_TYPES: frozenset[ActivityType] = frozenset({ActivityType.RUN})


def classify(sport_type: object, type: object) -> ActivityType:
    """Classify a Strava activity, treating `sport_type` as authoritative.

    `sport_type` is Strava's newer, granular field: when present (a string) it
    decides the result — mapped, or `OTHER` if unrecognised. `type` (the older,
    coarser field) is consulted ONLY when `sport_type` is absent, so an unmapped
    granular type (e.g. Pilates, whose coarse `type` is "Workout") is never
    mis-coarsened. Inputs are untyped (raw JSON); non-strings resolve to OTHER.
    """
    if isinstance(sport_type, str):
        return _STRAVA_TO_ACTIVITY_TYPE.get(sport_type, ActivityType.OTHER)
    if isinstance(type, str):
        return _STRAVA_TO_ACTIVITY_TYPE.get(type, ActivityType.OTHER)
    return ActivityType.OTHER


def is_cardio(activity_type: ActivityType) -> bool:
    """Return True if per-second streams should be fetched for this type."""
    return activity_type in _CARDIO_TYPES

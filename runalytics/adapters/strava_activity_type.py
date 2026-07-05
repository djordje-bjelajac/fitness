"""Pure mapping of Strava's activity vocabulary onto the domain `ActivityType`.

This is the *only* place Strava's `sport_type`/`type` string labels are known —
the domain stays free of provider vocabulary. `classify` is total: an unknown or
absent label resolves to `ActivityType.OTHER` and never raises.
"""

from runalytics.domain.models import ActivityType

# Strava `sport_type` (preferred) / `type` labels → domain ActivityType.
# Strava has no dedicated HYROX label; functional formats (HYROX/CrossFit/HIIT/
# generic Workout) collapse onto FUNCTIONAL until later stages need finer grain.
_STRAVA_TO_ACTIVITY_TYPE: dict[str, ActivityType] = {
    "Run": ActivityType.RUN,
    "TrailRun": ActivityType.RUN,
    "VirtualRun": ActivityType.RUN,
    "WeightTraining": ActivityType.STRENGTH,
    "Workout": ActivityType.FUNCTIONAL,
    "Crossfit": ActivityType.FUNCTIONAL,
    "HighIntensityIntervalTraining": ActivityType.FUNCTIONAL,
    "Yoga": ActivityType.MOBILITY,
}

# Types whose per-second streams are worth fetching. Stage 1: runs only.
_CARDIO_TYPES: frozenset[ActivityType] = frozenset({ActivityType.RUN})


def classify(sport_type: object, type: object) -> ActivityType:
    """Classify a Strava activity by its `sport_type`, falling back to `type`.

    `sport_type` is Strava's newer, more granular field and takes precedence.
    Inputs are untyped (raw JSON), so non-strings are tolerated and map to OTHER.
    """
    for label in (sport_type, type):
        if isinstance(label, str):
            mapped = _STRAVA_TO_ACTIVITY_TYPE.get(label)
            if mapped is not None:
                return mapped
    return ActivityType.OTHER


def is_cardio(activity_type: ActivityType) -> bool:
    """Return True if per-second streams should be fetched for this type."""
    return activity_type in _CARDIO_TYPES

class RunalyticsError(Exception):
    """Base exception for all runalytics errors."""


class ActivityLoadError(RunalyticsError):
    """Raised when an activity file cannot be read or decoded."""


class NoActivitiesError(RunalyticsError):
    """Raised when no activities are available to analyze."""


class InvalidDistanceError(RunalyticsError):
    """Raised when a requested distance is not positive."""

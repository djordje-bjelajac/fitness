class RunalyticsError(Exception):
    """Base exception for all runalytics errors."""


class ActivityLoadError(RunalyticsError):
    """Raised when an activity file cannot be read or decoded."""


class NoActivitiesError(RunalyticsError):
    """Raised when no activities are available to analyze."""


class InvalidDistanceError(RunalyticsError):
    """Raised when a requested distance is not positive."""


class ConfigError(RunalyticsError):
    """Raised when credentials configuration is missing or invalid."""


class StravaAuthError(RunalyticsError):
    """Raised when Strava OAuth or token refresh fails."""


class StravaApiError(RunalyticsError):
    """Raised when a non-auth Strava API call fails (includes rate limiting)."""


class ActivityImportError(RunalyticsError):
    """Raised when importing activities fails."""

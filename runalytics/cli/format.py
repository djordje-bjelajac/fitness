"""Presentation helpers: format domain values (min/km, seconds) for display."""


def format_pace(pace_min_km: float | None) -> str:
    """Format a decimal-minutes pace as ``M:SS/km``."""
    if pace_min_km is None:
        return "—"
    minutes = int(pace_min_km)
    seconds = round((pace_min_km - minutes) * 60)
    if seconds == 60:
        minutes, seconds = minutes + 1, 0
    return f"{minutes}:{seconds:02d}/km"


def format_duration(seconds: float | None) -> str:
    """Format seconds as ``H:MM:SS`` or ``M:SS``."""
    if seconds is None:
        return "—"
    total = int(round(seconds))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"

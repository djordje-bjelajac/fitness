from runalytics.domain import analysis
from runalytics.domain.exceptions import InvalidDistanceError, NoActivitiesError
from runalytics.domain.models import Effort, PacePlan, Run, RunRecommendations
from runalytics.domain.ports.activity_source import ActivitySource


class RecommendationService:
    """Query service: reads run history and produces recommendations.

    Depends only on the ActivitySource port. All calculation lives in the
    domain analysis module; this layer orchestrates loading and guards the
    empty-history case.
    """

    def __init__(self, activity_source: ActivitySource) -> None:
        self._activity_source = activity_source

    def list_runs(self) -> list[Run]:
        """Return all runs, oldest to newest."""
        return self._activity_source.load()

    def recommend(
        self, window_weeks: int | None = analysis.DEFAULT_WINDOW_WEEKS
    ) -> RunRecommendations:
        """Build recommendations from runs within the recency window."""
        runs = self._activity_source.load()
        if not runs:
            raise NoActivitiesError("No runs available to analyze.")
        return analysis.recommend(runs, window_weeks)

    def pace_plan(
        self,
        distance_km: float,
        effort: Effort = Effort.EASY,
        split_pct: float = analysis.DEFAULT_SPLIT_PCT,
        window_weeks: int | None = analysis.DEFAULT_WINDOW_WEEKS,
    ) -> PacePlan:
        """Build a per-km pace plan for the next run of `distance_km`."""
        if distance_km <= 0:
            raise InvalidDistanceError("Distance must be greater than zero.")
        runs = self._activity_source.load()
        if not runs:
            raise NoActivitiesError("No runs available to analyze.")
        return analysis.plan_pace(runs, distance_km, effort, split_pct, window_weeks)

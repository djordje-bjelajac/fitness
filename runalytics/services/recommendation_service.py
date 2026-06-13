from runalytics.domain import analysis
from runalytics.domain.exceptions import NoActivitiesError
from runalytics.domain.models import Run, RunRecommendations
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

    def recommend(self) -> RunRecommendations:
        """Build data-driven recommendations from the full run history."""
        runs = self._activity_source.load()
        if not runs:
            raise NoActivitiesError("No runs available to analyze.")
        return analysis.recommend(runs)

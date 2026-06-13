from dataclasses import dataclass
from pathlib import Path

from runalytics.adapters.fit_activity_source import FitActivitySource
from runalytics.domain.ports.activity_source import ActivitySource
from runalytics.services.recommendation_service import RecommendationService

DEFAULT_DATA_DIR = Path("data")


@dataclass
class App:
    """Holds service instances wired with their adapters."""

    activity_source: ActivitySource
    recommendation_service: RecommendationService


def create_app(data_dir: Path = DEFAULT_DATA_DIR) -> App:
    """Build the application object graph."""
    activity_source = FitActivitySource(data_dir)
    recommendation_service = RecommendationService(activity_source)
    return App(
        activity_source=activity_source,
        recommendation_service=recommendation_service,
    )

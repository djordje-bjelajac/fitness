from dataclasses import dataclass
from pathlib import Path

from runalytics.adapters.fit_activity_source import FitActivitySource
from runalytics.adapters.json_activity_store import JsonActivityStore
from runalytics.adapters.strava_api_client import StravaApiClient
from runalytics.adapters.strava_auth import StravaAuth
from runalytics.adapters.strava_json_activity_source import StravaJsonActivitySource
from runalytics.config.settings import DEFAULT_CONFIG_DIR, StravaConfig, token_cache_path
from runalytics.domain.exceptions import ConfigError
from runalytics.domain.ports.activity_source import ActivitySource
from runalytics.services.import_service import ImportService
from runalytics.services.recommendation_service import RecommendationService

DEFAULT_DATA_DIR = Path("data")
_STRAVA_SUBDIR = "strava"


@dataclass
class App:
    """Holds service instances wired with their adapters."""

    activity_source: ActivitySource
    recommendation_service: RecommendationService
    import_service: ImportService | None = None


def create_app(
    data_dir: Path = DEFAULT_DATA_DIR,
    source: str = "fit",
    config_dir: Path = DEFAULT_CONFIG_DIR,
) -> App:
    """Build the application object graph.

    `source` selects the read side ("fit" or "strava"). The command-side
    ImportService is wired only when Strava credentials are configured.
    """
    store_dir = data_dir / _STRAVA_SUBDIR

    activity_source: ActivitySource
    if source == "strava":
        activity_source = StravaJsonActivitySource(store_dir)
    else:
        activity_source = FitActivitySource(data_dir)

    recommendation_service = RecommendationService(activity_source)
    import_service = _create_import_service(store_dir, config_dir)

    return App(
        activity_source=activity_source,
        recommendation_service=recommendation_service,
        import_service=import_service,
    )


def _create_import_service(store_dir: Path, config_dir: Path) -> ImportService | None:
    """Wire the Strava import command when credentials are configured."""
    try:
        config = StravaConfig.load(config_dir)
    except ConfigError:
        return None
    auth = StravaAuth(config, token_cache_path(config_dir))
    return ImportService(StravaApiClient(auth), JsonActivityStore(store_dir))

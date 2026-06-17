from abc import ABC, abstractmethod
from datetime import datetime

from runalytics.domain.models import RemoteActivity


class RemoteActivitySource(ABC):
    """An outbound port for fetching activities from a remote provider."""

    @abstractmethod
    def fetch_run_activities(self, since: datetime | None) -> list[RemoteActivity]:
        """Return run activities, optionally only those started after `since`."""
        ...

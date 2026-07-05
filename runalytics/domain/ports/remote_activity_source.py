from abc import ABC, abstractmethod
from datetime import datetime

from runalytics.domain.models import RemoteActivity


class RemoteActivitySource(ABC):
    """An outbound port for fetching activities from a remote provider."""

    @abstractmethod
    def fetch_activities(self, since: datetime | None) -> list[RemoteActivity]:
        """Return activities of all types, optionally only those started after `since`."""
        ...

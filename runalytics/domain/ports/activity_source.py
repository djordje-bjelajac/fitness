from abc import ABC, abstractmethod

from runalytics.domain.models import Run


class ActivitySource(ABC):
    """A source of recorded run activities (e.g. a directory of FIT files)."""

    @abstractmethod
    def load(self) -> list[Run]:
        """Return all available runs, ordered oldest to newest."""
        ...

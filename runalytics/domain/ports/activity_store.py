from abc import ABC, abstractmethod
from datetime import datetime


class ActivityStore(ABC):
    """An outbound port for persisting and inspecting imported activities."""

    @abstractmethod
    def save(self, external_id: str, raw_json: str) -> None:
        """Persist one activity's raw payload, keyed by its external id."""
        ...

    @abstractmethod
    def existing_ids(self) -> set[str]:
        """Return the external ids already stored."""
        ...

    @abstractmethod
    def latest_start_time(self) -> datetime | None:
        """Return the most recent stored activity start time, or None if empty."""
        ...

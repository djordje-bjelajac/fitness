from datetime import datetime
from unittest.mock import MagicMock

from runalytics.domain.models import ImportResult, RemoteActivity
from runalytics.domain.ports.activity_store import ActivityStore
from runalytics.domain.ports.remote_activity_source import RemoteActivitySource
from runalytics.services.import_service import ImportService


def _activity(external_id: str) -> RemoteActivity:
    return RemoteActivity(external_id=external_id, start_time=datetime(2026, 1, 1), raw_json="{}")


def test_import_new_persists_only_activities_not_already_stored() -> None:
    remote = MagicMock(spec=RemoteActivitySource)
    store = MagicMock(spec=ActivityStore)
    store.latest_start_time.return_value = None
    store.existing_ids.return_value = {"1"}
    remote.fetch_run_activities.return_value = [_activity("1"), _activity("2")]

    result = ImportService(remote, store).import_new()

    assert result == ImportResult(fetched=2, imported=1, skipped=1)
    store.save.assert_called_once_with("2", "{}")


def test_import_new_incremental_uses_stored_watermark() -> None:
    remote = MagicMock(spec=RemoteActivitySource)
    store = MagicMock(spec=ActivityStore)
    store.latest_start_time.return_value = datetime(2026, 6, 1)
    store.existing_ids.return_value = set()
    remote.fetch_run_activities.return_value = []

    ImportService(remote, store).import_new(full=False)

    remote.fetch_run_activities.assert_called_once_with(datetime(2026, 6, 1))


def test_import_new_full_ignores_watermark() -> None:
    remote = MagicMock(spec=RemoteActivitySource)
    store = MagicMock(spec=ActivityStore)
    store.existing_ids.return_value = set()
    remote.fetch_run_activities.return_value = []

    ImportService(remote, store).import_new(full=True)

    remote.fetch_run_activities.assert_called_once_with(None)
    store.latest_start_time.assert_not_called()

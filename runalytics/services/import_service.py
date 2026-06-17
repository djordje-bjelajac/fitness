from runalytics.domain.exceptions import ActivityImportError
from runalytics.domain.models import ImportResult
from runalytics.domain.ports.activity_store import ActivityStore
from runalytics.domain.ports.remote_activity_source import RemoteActivitySource


class ImportService:
    """Command service: fetch activities from a remote source and persist them.

    The write side of CQS — strictly separate from the read-only
    RecommendationService. Depends only on the RemoteActivitySource and
    ActivityStore ports.
    """

    def __init__(
        self,
        remote_activity_source: RemoteActivitySource,
        activity_store: ActivityStore,
    ) -> None:
        self._remote = remote_activity_source
        self._store = activity_store

    def import_new(self, full: bool = False) -> ImportResult:
        """Fetch and persist activities not already stored.

        Incremental by default (only activities newer than the latest stored);
        `full=True` backfills the entire history. Idempotent: activities already
        present are skipped. Auth/API errors propagate; already-stored activities
        are untouched and a re-run resumes from the latest stored start time.
        """
        since = None if full else self._store.latest_start_time()
        fetched = self._remote.fetch_run_activities(since)
        existing = self._store.existing_ids()

        imported = 0
        skipped = 0
        for activity in fetched:
            if activity.external_id in existing:
                skipped += 1
                continue
            try:
                self._store.save(activity.external_id, activity.raw_json)
            except OSError as e:
                raise ActivityImportError(
                    f"Failed to store activity {activity.external_id}: {e}"
                ) from e
            imported += 1

        return ImportResult(fetched=len(fetched), imported=imported, skipped=skipped)

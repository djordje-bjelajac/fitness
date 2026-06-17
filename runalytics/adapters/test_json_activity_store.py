import json
from datetime import datetime
from pathlib import Path

from runalytics.adapters.json_activity_store import JsonActivityStore


def _payload(start_date: str) -> str:
    return json.dumps({"activity": {"start_date": start_date}})


def test_save_writes_file_and_lists_id(tmp_path: Path) -> None:
    store = JsonActivityStore(tmp_path)

    store.save("123", _payload("2026-06-17T10:00:00Z"))

    assert (tmp_path / "123.json").exists()
    assert store.existing_ids() == {"123"}


def test_latest_start_time_returns_max(tmp_path: Path) -> None:
    store = JsonActivityStore(tmp_path)
    store.save("1", _payload("2026-06-10T10:00:00Z"))
    store.save("2", _payload("2026-06-17T10:00:00Z"))

    assert store.latest_start_time() == datetime(2026, 6, 17, 10, 0, 0)


def test_empty_or_missing_store_is_safe(tmp_path: Path) -> None:
    store = JsonActivityStore(tmp_path / "missing")

    assert store.existing_ids() == set()
    assert store.latest_start_time() is None

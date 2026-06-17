from pathlib import Path

import pytest

from runalytics.config.settings import StravaConfig
from runalytics.domain.exceptions import ConfigError


def test_save_then_load_roundtrips(tmp_path: Path) -> None:
    config = StravaConfig(client_id="cid", client_secret="secret", refresh_token="refresh")
    config.save(tmp_path)

    assert StravaConfig.load(tmp_path) == config


def test_save_uses_owner_only_permissions(tmp_path: Path) -> None:
    StravaConfig("a", "b", "c").save(tmp_path)

    mode = (tmp_path / "strava.json").stat().st_mode & 0o777
    assert mode == 0o600


def test_load_missing_credentials_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        StravaConfig.load(tmp_path)

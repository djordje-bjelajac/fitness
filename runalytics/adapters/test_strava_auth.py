import json
from pathlib import Path

from runalytics.adapters.strava_auth import StravaAuth
from runalytics.config.settings import StravaConfig


def test_build_authorize_url_includes_client_and_scope() -> None:
    url = StravaAuth.build_authorize_url("123")

    assert "client_id=123" in url
    assert "activity%3Aread_all" in url  # urlencoded scope


def test_access_token_returns_fresh_cached_token_without_network(tmp_path: Path) -> None:
    cache = tmp_path / "token.json"
    cache.write_text(json.dumps({"access_token": "cached", "expires_at": 9_999_999_999}))
    auth = StravaAuth(StravaConfig("a", "b", "c"), cache)

    # No urlopen is patched; a network call would fail. A fresh cache must short-circuit.
    assert auth.access_token() == "cached"

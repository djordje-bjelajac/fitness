"""Strava OAuth: one-time code exchange and on-demand access-token refresh.

External contract (https://www.strava.com):
  - GET  /oauth/authorize  — user-facing consent (we only build the URL)
  - POST /oauth/token      — code→token exchange and refresh-token grant

Access tokens are short-lived (~6h); we cache the token and its expiry on disk
and refresh only when stale. Secrets and tokens are never logged.
"""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from runalytics.config.settings import StravaConfig
from runalytics.domain.exceptions import StravaAuthError

_DEFAULT_BASE_URL = "https://www.strava.com"
_DEFAULT_SCOPE = "activity:read_all"
_EXPIRY_BUFFER_S = 60


def _post_token(base_url: str, fields: dict[str, str]) -> dict[str, object]:
    url = f"{base_url}/oauth/token"
    data = urllib.parse.urlencode(fields).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data)) as response:
            payload: object = json.loads(response.read())
    except (urllib.error.URLError, json.JSONDecodeError, ValueError) as e:
        raise StravaAuthError(f"Strava token request failed: {e}") from e
    if not isinstance(payload, dict):
        raise StravaAuthError("Unexpected Strava token response.")
    return payload


class StravaAuth:
    """Provides valid bearer tokens, refreshing and caching as needed."""

    def __init__(
        self,
        config: StravaConfig,
        token_cache: Path,
        base_url: str = _DEFAULT_BASE_URL,
    ) -> None:
        self._config = config
        self._token_cache = token_cache
        self._base_url = base_url

    @staticmethod
    def build_authorize_url(
        client_id: str,
        redirect_uri: str = "http://localhost",
        scope: str = _DEFAULT_SCOPE,
        base_url: str = _DEFAULT_BASE_URL,
    ) -> str:
        """Build the consent URL the user opens to obtain an authorization code."""
        query = urllib.parse.urlencode(
            {
                "client_id": client_id,
                "response_type": "code",
                "redirect_uri": redirect_uri,
                "approval_prompt": "force",
                "scope": scope,
            }
        )
        return f"{base_url}/oauth/authorize?{query}"

    @staticmethod
    def exchange_code(
        client_id: str,
        client_secret: str,
        code: str,
        base_url: str = _DEFAULT_BASE_URL,
    ) -> str:
        """Exchange an authorization code for a long-lived refresh token."""
        payload = _post_token(
            base_url,
            {
                "client_id": client_id,
                "client_secret": client_secret,
                "code": code,
                "grant_type": "authorization_code",
            },
        )
        refresh_token = payload.get("refresh_token")
        if not isinstance(refresh_token, str):
            raise StravaAuthError("Strava did not return a refresh token.")
        return refresh_token

    def access_token(self) -> str:
        """Return a valid access token, using the cache when still fresh."""
        cached = self._read_cache()
        if cached is not None:
            return cached

        payload = _post_token(
            self._base_url,
            {
                "client_id": self._config.client_id,
                "client_secret": self._config.client_secret,
                "refresh_token": self._config.refresh_token,
                "grant_type": "refresh_token",
            },
        )
        token = payload.get("access_token")
        expires_at = payload.get("expires_at")
        if not isinstance(token, str) or not isinstance(expires_at, int):
            raise StravaAuthError("Strava did not return a valid access token.")
        self._write_cache(token, expires_at)
        return token

    def _read_cache(self) -> str | None:
        if not self._token_cache.exists():
            return None
        try:
            data: object = json.loads(self._token_cache.read_text())
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(data, dict):
            return None
        token = data.get("access_token")
        expires_at = data.get("expires_at")
        if isinstance(token, str) and isinstance(expires_at, int):
            if expires_at - _EXPIRY_BUFFER_S > time.time():
                return token
        return None

    def _write_cache(self, token: str, expires_at: int) -> None:
        self._token_cache.parent.mkdir(parents=True, exist_ok=True)
        self._token_cache.write_text(json.dumps({"access_token": token, "expires_at": expires_at}))
        self._token_cache.chmod(0o600)

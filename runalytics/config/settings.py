"""Strava credentials, loaded from / saved to a home-directory config file.

The config holds the OAuth client identity and the long-lived refresh token.
Secrets live outside the repository (under ``~/.config/runalytics``) and the
file is written with owner-only permissions — never committed, never logged.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from runalytics.domain.exceptions import ConfigError

DEFAULT_CONFIG_DIR = Path.home() / ".config" / "runalytics"
_CONFIG_FILE = "strava.json"
_TOKEN_CACHE_FILE = "strava_token.json"


def token_cache_path(config_dir: Path = DEFAULT_CONFIG_DIR) -> Path:
    """Location of the cached access token."""
    return config_dir / _TOKEN_CACHE_FILE


@dataclass(frozen=True)
class StravaConfig:
    """OAuth client identity plus the athlete's refresh token."""

    client_id: str
    client_secret: str
    refresh_token: str

    @classmethod
    def load(cls, config_dir: Path = DEFAULT_CONFIG_DIR) -> "StravaConfig":
        """Read credentials from ``<config_dir>/strava.json``.

        Raises ConfigError if the file is missing or incomplete.
        """
        path = config_dir / _CONFIG_FILE
        if not path.exists():
            raise ConfigError(f"No Strava credentials at {path}. Run `runalytics auth` first.")
        try:
            data: object = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError) as e:
            raise ConfigError(f"Could not read Strava credentials at {path}: {e}") from e
        if not isinstance(data, dict):
            raise ConfigError(f"Malformed Strava credentials at {path}.")
        try:
            return cls(
                client_id=str(data["client_id"]),
                client_secret=str(data["client_secret"]),
                refresh_token=str(data["refresh_token"]),
            )
        except KeyError as e:
            raise ConfigError(f"Strava credentials at {path} missing field {e}.") from e

    def save(self, config_dir: Path = DEFAULT_CONFIG_DIR) -> Path:
        """Write credentials to ``<config_dir>/strava.json`` with 0o600 perms."""
        config_dir.mkdir(parents=True, exist_ok=True)
        path = config_dir / _CONFIG_FILE
        path.write_text(
            json.dumps(
                {
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "refresh_token": self.refresh_token,
                },
                indent=2,
            )
        )
        path.chmod(0o600)
        return path

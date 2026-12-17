"""Runtime configuration, read from environment variables (and a local .env file)."""

import os
from collections.abc import Mapping
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, SecretStr

DEFAULT_BASE_URL = "https://www.propertymasterpro.com.de"
TOKEN_ENV = "PROPERTYMASTER_API_TOKEN"
BASE_URL_ENV = "PROPERTYMASTER_BASE_URL"


class ConfigError(Exception):
    """Raised at startup when the configuration is unusable."""


class Settings(BaseModel):
    """Immutable settings. `SecretStr` prints as '**********', so the token cannot leak through repr() or logs."""

    model_config = ConfigDict(frozen=True)

    base_url: str
    api_token: SecretStr


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    """Build Settings, or raise ConfigError if the token is missing.

    With no argument it reads the real environment after loading a `.env` file from the
    working directory (variables already set in the environment win over the file).
    Tests pass their own mapping so they never touch the real environment.
    """
    if environ is None:
        # Explicitly the working directory (which `uv --directory <path>` sets), not a search of parent folders.
        # A missing file is ignored. override=False (the default) keeps real environment variables on top.
        load_dotenv(Path.cwd() / ".env")
        environ = os.environ

    token = environ.get(TOKEN_ENV, "").strip()
    # People often paste the whole "Bearer xxx" header value; accept that.
    if token.lower().startswith("bearer "):
        token = token[7:].strip()
    if not token:
        raise ConfigError(
            f"{TOKEN_ENV} is not set. Put a JWT in your environment or in a .env file "
            "(see .env.example). The server will not start without it."
        )

    base_url = environ.get(BASE_URL_ENV, "").strip() or DEFAULT_BASE_URL
    if not base_url.startswith(("https://", "http://")):
        raise ConfigError(f"{BASE_URL_ENV} must start with https:// or http://")

    return Settings(base_url=base_url.rstrip("/"), api_token=SecretStr(token))

"""Configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


class ConfigError(Exception):
    """Raised when required configuration is missing or invalid."""


@dataclass(frozen=True, slots=True)
class Settings:
    """Everything the server needs, plus the boundaries it must not cross.

    The scoping fields are not preferences — they are the security model.  The
    Coolify API token is an instance-wide capability (Coolify scopes are
    ``read``/``write``/``deploy``/``root``, never per project), so "only touch
    this project" can only be enforced here, above the token.
    """

    coolify_base_url: str
    coolify_token: str
    coolify_project_uuid: str
    coolify_server_uuid: str
    coolify_environment: str

    gitea_base_url: str
    gitea_token: str
    gitea_org: str

    domain_suffix: str
    # Tomma om publicering inte är påslaget — publish_app vägrar då.
    cloudflare_token: str = ""
    cloudflare_account_id: str = ""
    request_timeout: float = 30.0

    @classmethod
    def from_env(cls) -> Settings:
        def req(name: str) -> str:
            value = os.environ.get(name, "").strip()
            if not value:
                raise ConfigError(f"Missing required environment variable: {name}")
            return value

        suffix = os.environ.get("APPBYGGAREN_DOMAIN_SUFFIX", "").strip().lstrip(".")
        if not suffix:
            raise ConfigError("Missing required environment variable: APPBYGGAREN_DOMAIN_SUFFIX")

        return cls(
            coolify_base_url=req("COOLIFY_BASE_URL").rstrip("/"),
            coolify_token=req("COOLIFY_TOKEN"),
            coolify_project_uuid=req("COOLIFY_PROJECT_UUID"),
            coolify_server_uuid=req("COOLIFY_SERVER_UUID"),
            coolify_environment=os.environ.get("COOLIFY_ENVIRONMENT", "production").strip()
            or "production",
            gitea_base_url=req("GITEA_BASE_URL").rstrip("/"),
            gitea_token=req("GITEA_TOKEN"),
            gitea_org=req("GITEA_ORG"),
            domain_suffix=suffix,
            cloudflare_token=os.environ.get("CLOUDFLARE_ACCESS_TOKEN", "").strip(),
            cloudflare_account_id=os.environ.get("CLOUDFLARE_ACCOUNT_ID", "").strip(),
        )

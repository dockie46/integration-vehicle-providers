"""Tesla Fleet credentials (file or environment)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_AUDIENCE = "https://fleet-api.prd.eu.vn.cloud.tesla.com"
DEFAULT_TOKEN_URL = "https://fleet-auth.prd.vn.cloud.tesla.com/oauth2/v3/token"


class TeslaAuthError(RuntimeError):
    """Raised when Tesla credentials are missing or invalid."""


@dataclass(frozen=True, slots=True)
class TeslaCredentials:
    client_id: str
    client_secret: str
    refresh_token: str
    audience: str = DEFAULT_AUDIENCE
    token_url: str = DEFAULT_TOKEN_URL
    access_token: str = ""
    expires_at: float | None = None


def load_credentials(path: Path | None = None) -> TeslaCredentials:
    """Load from credentials/tesla.json or TESLA_* environment variables."""
    if path is not None and path.exists():
        data = json.loads(path.read_text())
        creds = TeslaCredentials(
            client_id=(data.get("client_id") or "").strip(),
            client_secret=(data.get("client_secret") or "").strip(),
            refresh_token=(data.get("refresh_token") or "").strip(),
            audience=(data.get("audience") or DEFAULT_AUDIENCE).strip(),
            token_url=(data.get("token_url") or DEFAULT_TOKEN_URL).strip(),
            access_token=(data.get("access_token") or "").strip(),
            expires_at=data.get("expires_at"),
        )
        if not (creds.client_id and creds.client_secret and creds.refresh_token):
            raise TeslaAuthError(
                "Tesla credentials incomplete in file.\n"
                "Need client_id, client_secret, and refresh_token."
            )
        return creds

    creds = TeslaCredentials(
        client_id=(os.environ.get("TESLA_CLIENT_ID") or "").strip(),
        client_secret=(os.environ.get("TESLA_CLIENT_SECRET") or "").strip(),
        refresh_token=(os.environ.get("TESLA_REFRESH_TOKEN") or "").strip(),
        audience=(os.environ.get("TESLA_AUDIENCE") or DEFAULT_AUDIENCE).strip(),
        token_url=(os.environ.get("TESLA_TOKEN_URL") or DEFAULT_TOKEN_URL).strip(),
        access_token=(os.environ.get("TESLA_ACCESS_TOKEN") or "").strip(),
        expires_at=None,
    )
    if not (creds.client_id and creds.client_secret and creds.refresh_token):
        raise TeslaAuthError(
            "Tesla credentials missing.\n"
            "Set credentials/tesla.json or env "
            "TESLA_CLIENT_ID, TESLA_CLIENT_SECRET, TESLA_REFRESH_TOKEN."
        )
    return creds

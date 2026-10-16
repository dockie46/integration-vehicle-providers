"""Tessie API token (file or environment)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from .client import TessieAuthError


def load_api_token(path: Path | None = None) -> str:
    """Load the token from ``credentials/tessie.json`` or ``TESSIE_API_TOKEN``.

    The file form is ``{"api_token": "..."}``.
    """
    if path is not None and path.exists():
        data = json.loads(path.read_text())
        token = (data.get("api_token") or "").strip()
        if not token:
            raise TessieAuthError(f"{path.name} has no api_token")
        return token
    token = (os.environ.get("TESSIE_API_TOKEN") or "").strip()
    if not token:
        raise TessieAuthError(
            "Tessie token missing: add credentials/tessie.json or set TESSIE_API_TOKEN"
        )
    return token

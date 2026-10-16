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
    file_error: str | None = None
    if path is not None and path.exists():
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            data = None
        token = data.get("api_token") if isinstance(data, dict) else None
        if isinstance(token, str) and token.strip():
            return token.strip()
        file_error = f"{path.name} has no usable api_token"
    token = (os.environ.get("TESSIE_API_TOKEN") or "").strip()
    if not token:
        raise TessieAuthError(
            file_error
            or "Tessie token missing: add credentials/tessie.json "
            "or set TESSIE_API_TOKEN"
        )
    return token

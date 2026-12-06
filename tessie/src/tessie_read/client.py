"""Tessie API HTTP client (vehicles, state, drives)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any
from urllib.parse import quote

import httpx

from .mapping import parse_drives, parse_path, parse_vehicle_list, parse_vehicle_state

BASE_URL = "https://api.tessie.com"


class TessieApiError(RuntimeError):
    """Raised when a Tessie API call fails."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class TessieAuthError(TessieApiError):
    """Token missing, invalid, or not allowed."""


class TessieVehicleInactiveError(TessieApiError):
    """Tessie has no data for this vehicle (HTTP 403 'Vehicle is not active')."""


class TessieClient:
    """Sync Tessie client. The token is only held in the HTTP client headers."""

    def __init__(
        self,
        api_token: str,
        *,
        base_url: str = BASE_URL,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        token = (api_token or "").strip()
        if not token:
            raise TessieAuthError("Tessie API token is empty")
        self._http = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            transport=transport,
            timeout=60.0,
        )

    def __repr__(self) -> str:
        return "TessieClient(...)"

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> TessieClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def list_vehicles(self, limit: int | None = None) -> list[dict]:
        items = _parse(
            parse_vehicle_list, self._get("/vehicles", {"only_active": "false"})
        )
        return items[:limit] if limit is not None else items

    def get_state(self, vin: str) -> dict:
        return _parse(
            parse_vehicle_state,
            self._get(f"/{quote(vin, safe='')}/state", {"use_cache": "true"}),
        )

    def list_drives(
        self,
        vin: str,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = None,
    ) -> list[dict]:
        params: dict[str, str] = {"distance_format": "km"}
        if since is not None:
            params["from"] = str(_unix_seconds(since))
        if until is not None:
            params["to"] = str(_unix_seconds(until))
        if limit is not None:
            params["limit"] = str(limit)
        return _parse(parse_drives, self._get(f"/{quote(vin, safe='')}/drives", params))

    def get_path(
        self,
        vin: str,
        since: datetime,
        until: datetime,
        *,
        simplify: bool = True,
    ) -> list[dict]:
        params = {
            "from": str(_unix_seconds(since)),
            "to": str(_unix_seconds(until)),
            "simplify": "true" if simplify else "false",
        }
        return _parse(parse_path, self._get(f"/{quote(vin, safe='')}/path", params))

    def _get(self, path: str, params: dict[str, str]) -> dict:
        try:
            resp = self._http.get(path, params=params)
        except httpx.HTTPError as exc:
            raise TessieApiError("Tessie request failed (network error)") from exc
        if resp.status_code == 401:
            raise TessieAuthError("Tessie rejected the API token", status_code=401)
        if resp.status_code >= 400:
            message = _error_message(resp)
            if "not active" in message.lower():
                raise TessieVehicleInactiveError(
                    message or "Vehicle is not active", status_code=resp.status_code
                )
            if resp.status_code == 403:
                raise TessieAuthError(
                    "Tessie denied access (403)", status_code=resp.status_code
                )
            raise TessieApiError(
                f"Tessie request failed: {resp.status_code}",
                status_code=resp.status_code,
            )
        try:
            data = resp.json()
        except ValueError as exc:
            raise TessieApiError(
                "Tessie returned a non-JSON response", status_code=resp.status_code
            ) from exc
        if not isinstance(data, dict):
            raise TessieApiError(
                "Tessie returned an unexpected payload", status_code=resp.status_code
            )
        return data


def _parse(parser: Callable[[dict], Any], payload: dict) -> Any:
    try:
        return parser(payload)
    except (TypeError, ValueError, AttributeError) as exc:
        raise TessieApiError("Tessie returned an unexpected payload") from exc


def _unix_seconds(value: datetime) -> int:
    if value.tzinfo is None:
        raise ValueError("datetime must be timezone-aware (got naive datetime)")
    return int(value.timestamp())


def _error_message(resp: httpx.Response) -> str:
    try:
        data = resp.json()
    except ValueError:
        return ""
    if isinstance(data, dict):
        return str(data.get("error") or data.get("message") or "")
    return ""

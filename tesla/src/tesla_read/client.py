"""Tesla Fleet API HTTP client (list vehicles, vehicle_data, wake, refresh)."""

from __future__ import annotations

import time

import httpx

from .auth import TeslaCredentials
from .mapping import parse_vehicle_data, parse_vehicle_list

WAKE_SLEEP_SECONDS = 3.0
WAKE_MAX_ATTEMPTS = 4


class TeslaApiError(RuntimeError):
    """Raised when a Fleet API call fails."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class TeslaClient:
    """Sync Fleet API client with in-memory access-token refresh."""

    def __init__(
        self,
        credentials: TeslaCredentials,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._credentials = credentials
        self._access_token = credentials.access_token
        self._expires_at = credentials.expires_at
        self._refresh_token = credentials.refresh_token
        self._http = httpx.Client(transport=transport, timeout=30.0)

    @property
    def refresh_token(self) -> str:
        """Current refresh token (may rotate after a successful refresh)."""
        return self._refresh_token

    @classmethod
    def from_credentials(cls, credentials: TeslaCredentials) -> TeslaClient:
        return cls(credentials)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> TeslaClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def list_vehicles(self, limit: int | None = None) -> list[dict]:
        self._ensure_access_token()
        url = f"{self._credentials.audience.rstrip('/')}/api/1/vehicles"
        resp = self._http.get(url, headers=self._auth_headers())
        if resp.status_code >= 400:
            raise TeslaApiError(
                f"list vehicles failed: {resp.status_code}",
                status_code=resp.status_code,
            )
        items = parse_vehicle_list(resp.json())
        if limit is not None:
            return items[:limit]
        return items

    def get_vehicle_data(self, vin: str) -> dict:
        self._ensure_access_token()
        url = f"{self._credentials.audience.rstrip('/')}/api/1/vehicles/{vin}/vehicle_data"
        resp = self._http.get(url, headers=self._auth_headers())
        attempts = 0
        while (
            (resp.status_code == 408 or self._looks_asleep(resp))
            and attempts < WAKE_MAX_ATTEMPTS
        ):
            attempts += 1
            self._wake(vin)
            time.sleep(WAKE_SLEEP_SECONDS * attempts)
            resp = self._http.get(url, headers=self._auth_headers())
        if resp.status_code >= 400:
            raise TeslaApiError(
                f"vehicle_data failed for vin={vin[:8]}…: {resp.status_code}",
                status_code=resp.status_code,
            )
        return parse_vehicle_data(resp.json())

    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._access_token}"}

    def _ensure_access_token(self) -> None:
        now = time.time()
        if (
            self._access_token
            and self._expires_at is not None
            and self._expires_at > now
        ):
            return
        self._refresh_access_token()

    def _refresh_access_token(self) -> None:
        data = {
            "grant_type": "refresh_token",
            "client_id": self._credentials.client_id,
            "client_secret": self._credentials.client_secret,
            "refresh_token": self._refresh_token,
        }
        resp = self._http.post(self._credentials.token_url, data=data)
        if resp.status_code >= 400:
            raise TeslaApiError(
                f"token refresh failed: {resp.status_code}",
                status_code=resp.status_code,
            )
        body = resp.json()
        self._access_token = str(body["access_token"])
        if body.get("refresh_token"):
            self._refresh_token = str(body["refresh_token"])
        expires_in = int(body.get("expires_in") or 0)
        self._expires_at = time.time() + expires_in - 60

    def _wake(self, vin: str) -> None:
        url = f"{self._credentials.audience.rstrip('/')}/api/1/vehicles/{vin}/wake_up"
        self._http.post(url, headers=self._auth_headers())

    @staticmethod
    def _looks_asleep(resp: httpx.Response) -> bool:
        if resp.status_code != 408:
            # Some responses use 200 with error body; keep simple for v1.
            return False
        return True

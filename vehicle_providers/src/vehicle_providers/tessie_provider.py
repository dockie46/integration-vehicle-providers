"""Tessie vehicle provider adapter."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from tessie_read import TessieClient, load_api_token
from tessie_read.client import TessieAuthError

from .models import (
    DriveItem,
    DriveLogSnapshotItem,
    PathPoint,
    VehicleDataItem,
    VehicleItem,
)


class TessieProvider:
    name = "tessie"

    def __init__(self, client: TessieClient) -> None:
        self._client = client

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> TessieProvider:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    @classmethod
    def from_token(cls, token: str) -> TessieProvider:
        """Build from a ready token (apps that resolve it from a secrets store)."""
        return cls(TessieClient(token))

    @classmethod
    def available(cls, root: Path) -> bool:
        try:
            load_api_token(root / "credentials" / "tessie.json")
            return True
        except (TessieAuthError, ValueError, OSError):
            return False

    @classmethod
    def create(cls, root: Path) -> TessieProvider:
        return cls.from_token(load_api_token(root / "credentials" / "tessie.json"))

    def list_vehicles(self, limit: int | None = None) -> list[VehicleItem]:
        return [
            VehicleItem(
                provider=self.name,
                vin=row.get("vin") or "",
                id=str(row.get("id") or ""),
                display_name=row.get("display_name") or "",
                state=row.get("state") or "",
                active=row.get("active"),
            )
            for row in self._client.list_vehicles(limit=limit)
        ]

    def read_vehicle(self, vin: str) -> VehicleDataItem:
        row = self._client.get_state(vin)
        return VehicleDataItem(
            provider=self.name,
            vin=row.get("vin") or vin,
            display_name=row.get("display_name") or "",
            odometer_km=row.get("odometer_km"),
            latitude=row.get("latitude"),
            longitude=row.get("longitude"),
            heading=row.get("heading"),
            shift_state=row.get("shift_state"),
            speed=row.get("speed"),
            battery_level=row.get("battery_level"),
            charging_state=row.get("charging_state"),
            locked=row.get("locked"),
            recorded_at=row.get("recorded_at"),
        )

    def read_drive_log_snapshot(self, vin: str) -> DriveLogSnapshotItem:
        data = self.read_vehicle(vin)
        return DriveLogSnapshotItem(
            provider=data.provider,
            vin=data.vin,
            display_name=data.display_name,
            odometer_km=data.odometer_km,
            latitude=data.latitude,
            longitude=data.longitude,
            recorded_at=data.recorded_at,
            shift_state=data.shift_state,
            speed=data.speed,
        )

    def list_drives(
        self,
        vin: str,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[DriveItem]:
        return [
            DriveItem(provider=self.name, vin=vin, **row)
            for row in self._client.list_drives(vin, since=since, until=until)
        ]

    def get_path(
        self,
        vin: str,
        since: datetime,
        until: datetime,
    ) -> list[PathPoint]:
        return [
            PathPoint(latitude=row["latitude"], longitude=row["longitude"])
            for row in self._client.get_path(vin, since, until)
        ]

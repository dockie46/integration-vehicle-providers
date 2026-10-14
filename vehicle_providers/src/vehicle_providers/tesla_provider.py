"""Tesla Fleet vehicle provider adapter."""

from __future__ import annotations

from pathlib import Path

from tesla_read import TeslaClient, load_credentials
from tesla_read.auth import TeslaAuthError

from .models import DriveLogSnapshotItem, VehicleDataItem, VehicleItem


class TeslaProvider:
    name = "tesla"

    def __init__(self, client: TeslaClient) -> None:
        self._client = client

    @classmethod
    def available(cls, root: Path) -> bool:
        path = root / "credentials" / "tesla.json"
        if path.exists():
            try:
                load_credentials(path)
                return True
            except (TeslaAuthError, ValueError, OSError):
                return False
        try:
            load_credentials(None)
            return True
        except TeslaAuthError:
            return False

    @classmethod
    def create(cls, root: Path) -> TeslaProvider:
        path = root / "credentials" / "tesla.json"
        if path.exists():
            return cls(TeslaClient.from_credentials(load_credentials(path)))
        return cls(TeslaClient.from_credentials(load_credentials(None)))

    def list_vehicles(self, limit: int | None = None) -> list[VehicleItem]:
        rows = self._client.list_vehicles(limit=limit)
        return [
            VehicleItem(
                provider=self.name,
                vin=row.get("vin") or "",
                id=str(row.get("id") or ""),
                display_name=row.get("display_name") or "",
                state=row.get("state") or "",
            )
            for row in rows
        ]

    def read_vehicle(self, vin: str) -> VehicleDataItem:
        row = self._client.get_vehicle_data(vin)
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

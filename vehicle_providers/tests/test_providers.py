"""Unit tests for VehicleProviders factory."""

from __future__ import annotations

from vehicle_providers.models import DriveLogSnapshotItem, VehicleDataItem, VehicleItem
from vehicle_providers.registry import VehicleProviders


class _FakeTesla:
    name = "tesla"

    def list_vehicles(self, limit: int | None = None) -> list[VehicleItem]:
        items = [
            VehicleItem(
                provider="tesla",
                vin="VIN1",
                id="1",
                display_name="Red",
                state="online",
            )
        ]
        return items[:limit] if limit is not None else items

    def read_vehicle(self, vin: str) -> VehicleDataItem:
        return VehicleDataItem(
            provider="tesla",
            vin=vin,
            odometer_km=100.0,
            latitude=1.0,
            longitude=2.0,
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


def test_list_and_snapshot() -> None:
    p = VehicleProviders({"tesla": _FakeTesla()})
    assert p.list_vehicles("tesla")[0].vin == "VIN1"
    snap = p.read_drive_log_snapshot("VIN1", "tesla")
    assert snap.odometer_km == 100.0


def test_read_vehicle() -> None:
    p = VehicleProviders({"tesla": _FakeTesla()})
    data = p.read_vehicle("VIN1", "tesla")
    assert data.latitude == 1.0

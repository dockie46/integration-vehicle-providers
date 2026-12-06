"""Unit tests for VehicleProviders factory."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from vehicle_providers.base import UnsupportedCapabilityError
from vehicle_providers.models import (
    DriveItem,
    DriveLogSnapshotItem,
    PathPoint,
    VehicleDataItem,
    VehicleItem,
)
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


class _FakeTessie(_FakeTesla):
    name = "tessie"

    def list_drives(self, vin, since=None, until=None):
        return [DriveItem(provider="tessie", vin=vin, external_id="1")]


def test_list_drives_uses_first_capable_provider() -> None:
    p = VehicleProviders({"tesla": _FakeTesla(), "tessie": _FakeTessie()})  # type: ignore[arg-type]
    drives = p.list_drives("VIN1")
    assert [d.external_id for d in drives] == ["1"]


def test_list_drives_explicit_provider() -> None:
    p = VehicleProviders({"tesla": _FakeTesla(), "tessie": _FakeTessie()})  # type: ignore[arg-type]
    assert p.list_drives("VIN1", "tessie")[0].provider == "tessie"


def test_list_drives_unsupported_raises_clear_error() -> None:
    p = VehicleProviders({"tesla": _FakeTesla()})  # type: ignore[arg-type]
    with pytest.raises(UnsupportedCapabilityError, match="drive history"):
        p.list_drives("VIN1")
    with pytest.raises(UnsupportedCapabilityError):
        p.list_drives("VIN1", "tesla")


class _FakeTessiePath(_FakeTesla):
    name = "tessie"

    def get_path(self, vin, since, until):
        return [PathPoint(1.0, 2.0)]


def test_get_path_uses_first_capable_provider() -> None:
    t = datetime(2026, 10, 16, tzinfo=UTC)
    p = VehicleProviders({"tesla": _FakeTesla(), "tessie": _FakeTessiePath()})  # type: ignore[arg-type]
    assert p.get_path("VIN1", since=t, until=t) == [PathPoint(1.0, 2.0)]
    assert p.get_path("VIN1", "tessie", since=t, until=t) == [PathPoint(1.0, 2.0)]


def test_get_path_unsupported_raises_clear_error() -> None:
    t = datetime(2026, 10, 16, tzinfo=UTC)
    p = VehicleProviders({"tesla": _FakeTesla()})  # type: ignore[arg-type]
    with pytest.raises(UnsupportedCapabilityError, match="trip path"):
        p.get_path("VIN1", since=t, until=t)
    with pytest.raises(UnsupportedCapabilityError):
        p.get_path("VIN1", "tesla", since=t, until=t)

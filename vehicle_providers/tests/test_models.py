"""Unit tests for vehicle provider models."""

from __future__ import annotations

from vehicle_providers.models import DriveLogSnapshotItem, VehicleDataItem, VehicleItem


def test_vehicle_item_to_dict() -> None:
    item = VehicleItem(
        provider="tesla", vin="X", id="1", display_name="Red", state="online"
    )
    assert item.to_dict()["vin"] == "X"


def test_vehicle_data_and_snapshot_to_dict() -> None:
    data = VehicleDataItem(provider="tesla", vin="X", odometer_km=1.5)
    assert data.to_dict()["odometer_km"] == 1.5
    snap = DriveLogSnapshotItem(provider="tesla", vin="X", odometer_km=1.5)
    assert snap.to_dict()["vin"] == "X"

"""Unit tests for Fleet payload mapping."""

from __future__ import annotations

import json
from pathlib import Path

from tesla_read.mapping import drive_log_fields, parse_vehicle_data, parse_vehicle_list

FIX = Path(__file__).parent / "fixtures"


def test_parse_vehicle_list() -> None:
    payload = json.loads((FIX / "vehicles_list.json").read_text())
    items = parse_vehicle_list(payload)
    assert len(items) == 1
    assert items[0]["vin"] == "5YJ3E1EA0KF000001"
    assert items[0]["display_name"] == "Red"
    assert items[0]["state"] == "online"
    assert items[0]["id"] == "1234567890"


def test_parse_vehicle_data_converts_odometer_to_km() -> None:
    payload = json.loads((FIX / "vehicle_data.json").read_text())
    parsed = parse_vehicle_data(payload)
    assert parsed["vin"] == "5YJ3E1EA0KF000001"
    assert abs(parsed["odometer_km"] - 1609.344) < 0.01
    assert parsed["latitude"] == 50.08
    assert parsed["longitude"] == 14.42
    assert parsed["shift_state"] == "P"
    assert parsed["battery_level"] == 67
    assert parsed["locked"] is True


def test_drive_log_fields_subset() -> None:
    payload = json.loads((FIX / "vehicle_data.json").read_text())
    snap = drive_log_fields(parse_vehicle_data(payload))
    assert set(snap) >= {
        "vin",
        "display_name",
        "odometer_km",
        "latitude",
        "longitude",
        "shift_state",
        "speed",
        "recorded_at",
    }
    assert "battery_level" not in snap


def test_locked_none_when_missing() -> None:
    payload = {"response": {"vin": "X", "drive_state": {}, "vehicle_state": {}, "charge_state": {}}}
    parsed = parse_vehicle_data(payload)
    assert parsed["locked"] is None

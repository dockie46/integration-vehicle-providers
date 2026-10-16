"""Unit tests for tessie_read.mapping."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path

from tessie_read.mapping import (
    MILES_TO_KM,
    parse_drives,
    parse_vehicle_list,
    parse_vehicle_state,
)

FIX = Path(__file__).parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIX / name).read_text())


def test_parse_vehicle_list_maps_active_flag_and_name() -> None:
    items = parse_vehicle_list(_load("vehicles_list.json"))
    assert [i["vin"] for i in items] == ["XP7YGCEK0TB000001", "XP7YGCEK0TB000002"]
    assert items[0] == {
        "id": "2001",
        "vin": "XP7YGCEK0TB000001",
        "display_name": "Red",
        "state": "online",
        "active": True,
    }
    assert items[1]["active"] is False
    assert items[1]["display_name"] == ""


def test_parse_vehicle_list_empty_results() -> None:
    assert parse_vehicle_list({"results": []}) == []
    assert parse_vehicle_list({}) == []


def test_parse_drives_maps_fields_and_iso_utc() -> None:
    drives = parse_drives(_load("drives.json"))
    first = drives[0]
    assert first["external_id"] == "443642887"
    assert first["started_at"] == datetime.fromtimestamp(1792070650, tz=UTC).isoformat()
    assert first["start_odometer_km"] == 40685.19
    assert first["end_odometer_km"] == 40773.84
    assert first["distance_km"] == 88.64
    assert first["start_location"] == "Home"
    assert (first["end_lat"], first["end_lon"]) == (50.1, 14.1)


def test_parse_drives_null_values_become_none_and_row_without_id_skipped() -> None:
    drives = parse_drives(_load("drives.json"))
    assert [d["external_id"] for d in drives] == ["443642887", "443600001"]
    second = drives[1]
    assert second["start_odometer_km"] is None
    assert second["distance_km"] is None
    assert second["start_lat"] is None


def test_parse_drives_empty_results() -> None:
    assert parse_drives({"results": []}) == []
    assert parse_drives({}) == []


def test_parse_drives_handles_three_thousand_rows_quickly() -> None:
    rows = [
        {
            "id": i,
            "started_at": 1792000000 + i,
            "ended_at": 1792000100 + i,
            "starting_odometer": float(i),
            "ending_odometer": float(i) + 1.0,
            "odometer_distance": 1.0,
        }
        for i in range(3084)
    ]
    t0 = time.perf_counter()
    drives = parse_drives({"results": rows})
    assert len(drives) == 3084
    assert drives[-1]["external_id"] == "3083"
    assert time.perf_counter() - t0 < 1.0


def test_parse_vehicle_state_converts_miles_to_km() -> None:
    parsed = parse_vehicle_state(_load("state.json"))
    assert abs(parsed["odometer_km"] - 1000.0 * MILES_TO_KM) < 1e-6
    assert parsed["vin"] == "XP7YGCEK0TB000001"
    assert parsed["shift_state"] == "P"
    assert parsed["battery_level"] == 65
    assert parsed["locked"] is True
    assert parsed["recorded_at"].endswith("+00:00")


def test_parse_vehicle_state_missing_sections() -> None:
    parsed = parse_vehicle_state({"vin": "V"})
    assert parsed["odometer_km"] is None
    assert parsed["shift_state"] is None
    assert parsed["locked"] is None
    assert parsed["recorded_at"] is None


def test_non_dict_rows_are_skipped() -> None:
    from tessie_read.mapping import parse_drives, parse_vehicle_list

    assert parse_vehicle_list({"results": [1, None, "x"]}) == []
    assert parse_drives({"results": [1, None, "x"]}) == []


def test_non_numeric_values_become_none() -> None:
    from tessie_read.mapping import parse_drives, parse_vehicle_state

    rows = parse_drives({"results": [{"id": 1, "starting_odometer": "n/a"}]})
    assert rows[0]["start_odometer_km"] is None
    state = parse_vehicle_state(
        {
            "drive_state": {"latitude": "x"},
            "charge_state": {"battery_level": "full"},
            "vehicle_state": {"odometer": "n/a"},
        }
    )
    assert state["latitude"] is None
    assert state["battery_level"] is None
    assert state["odometer_km"] is None

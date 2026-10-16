"""Unit tests for tessie_read.mapping."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest
from tessie_read.mapping import (
    MILES_TO_KM,
    parse_drives,
    parse_path,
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


def test_parse_path_strings_in_order_and_whitespace_tolerant() -> None:
    points = parse_path(_load("path.json"))
    assert points == [
        {"latitude": 50.0, "longitude": 14.0},
        {"latitude": 50.001, "longitude": 14.001},
        {"latitude": 50.002, "longitude": 14.002},
        {"latitude": 50.003, "longitude": 14.003},
    ]


def test_parse_path_detail_objects() -> None:
    payload = {
        "results": [
            {"latitude": 1.5, "longitude": 2.5, "timestamp": 1792000000, "speed": 10},
            {"latitude": "3.5", "longitude": "4.5"},
        ]
    }
    assert parse_path(payload) == [
        {"latitude": 1.5, "longitude": 2.5},
        {"latitude": 3.5, "longitude": 4.5},
    ]


@pytest.mark.parametrize(
    "bad",
    [
        "abc",
        "1,2,3",
        "",
        ",",
        "1,",
        None,
        12,
        [],
        "91,0",
        "-91,0",
        "0,181",
        "0,-181",
        "nan,1",
        "1,inf",
        {"latitude": 1.0},
        {"longitude": 1.0},
        {"latitude": None, "longitude": None},
        {"latitude": "x", "longitude": 1},
    ],
)
def test_parse_path_skips_malformed_items(bad) -> None:
    payload = {"results": ["10,20", bad, "30,40"]}
    assert parse_path(payload) == [
        {"latitude": 10.0, "longitude": 20.0},
        {"latitude": 30.0, "longitude": 40.0},
    ]


def test_parse_path_empty_and_missing() -> None:
    assert parse_path({"results": []}) == []
    assert parse_path({}) == []
    assert parse_path({"results": None}) == []


def test_parse_path_three_thousand_points_fast() -> None:
    rows = [f"{50 + i / 100000:.5f},{14 + i / 100000:.5f}" for i in range(3000)]
    t0 = time.perf_counter()
    points = parse_path({"results": rows})
    assert len(points) == 3000
    assert points[0] == {"latitude": 50.0, "longitude": 14.0}
    assert points[-1]["latitude"] == pytest.approx(50.02999)
    assert time.perf_counter() - t0 < 1.0

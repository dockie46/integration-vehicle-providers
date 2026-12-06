"""Map Tessie API payloads to plain dicts."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any

MILES_TO_KM = 1.609344


def parse_vehicle_list(payload: dict) -> list[dict]:
    """Normalize GET /vehicles."""
    items: list[dict] = []
    for row in payload.get("results") or []:
        if not isinstance(row, dict):
            continue
        last_state = row.get("last_state")
        if not isinstance(last_state, dict):
            last_state = {}
        items.append(
            {
                "id": str(last_state.get("vehicle_id") or last_state.get("id") or ""),
                "vin": str(row.get("vin") or ""),
                "display_name": str(last_state.get("display_name") or ""),
                "state": str(last_state.get("state") or ""),
                "active": bool(row.get("is_active")),
            }
        )
    return items


def parse_vehicle_state(payload: dict) -> dict:
    """Normalize GET /{vin}/state (Tesla-style payload, odometer in miles)."""
    drive = payload.get("drive_state") or {}
    vehicle = payload.get("vehicle_state") or {}
    charge = payload.get("charge_state") or {}

    odometer_miles = vehicle.get("odometer")
    odometer_value = _float_or_none(odometer_miles)
    odometer_km = None if odometer_value is None else odometer_value * MILES_TO_KM

    return {
        "vin": str(payload.get("vin") or ""),
        "display_name": str(payload.get("display_name") or ""),
        "odometer_km": odometer_km,
        "latitude": _float_or_none(drive.get("latitude")),
        "longitude": _float_or_none(drive.get("longitude")),
        "heading": _float_or_none(drive.get("heading")),
        "shift_state": drive.get("shift_state"),
        "speed": _float_or_none(drive.get("speed")),
        "battery_level": _int_or_none(charge.get("battery_level")),
        "charging_state": charge.get("charging_state"),
        "locked": bool(vehicle["locked"]) if "locked" in vehicle else None,
        "recorded_at": _ms_to_iso(drive.get("timestamp")),
    }


def parse_drives(payload: dict) -> list[dict]:
    """Normalize GET /{vin}/drives requested with distance_format=km."""
    drives: list[dict] = []
    for row in payload.get("results") or []:
        if not isinstance(row, dict) or row.get("id") is None:
            continue
        drives.append(
            {
                "external_id": str(row["id"]),
                "started_at": _seconds_to_iso(row.get("started_at")),
                "ended_at": _seconds_to_iso(row.get("ended_at")),
                "start_odometer_km": _float_or_none(row.get("starting_odometer")),
                "end_odometer_km": _float_or_none(row.get("ending_odometer")),
                "distance_km": _float_or_none(row.get("odometer_distance")),
                "start_location": row.get("starting_location"),
                "end_location": row.get("ending_location"),
                "start_lat": _float_or_none(row.get("starting_latitude")),
                "start_lon": _float_or_none(row.get("starting_longitude")),
                "end_lat": _float_or_none(row.get("ending_latitude")),
                "end_lon": _float_or_none(row.get("ending_longitude")),
            }
        )
    return drives


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _int_or_none(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _seconds_to_iso(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value), tz=UTC).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _ms_to_iso(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value) / 1000.0, tz=UTC).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def parse_path(payload: dict) -> list[dict]:
    """Normalize GET /{vin}/path: "lat,lon" strings or detail objects."""
    points: list[dict] = []
    for item in payload.get("results") or []:
        coords = _coords(item)
        if coords is not None:
            points.append({"latitude": coords[0], "longitude": coords[1]})
    return points


def _coords(item: Any) -> tuple[float, float] | None:
    if isinstance(item, str):
        parts = item.split(",")
        if len(parts) != 2:
            return None
        lat, lon = (
            _float_or_none(parts[0].strip() or None),
            _float_or_none(parts[1].strip() or None),
        )
    elif isinstance(item, dict):
        lat, lon = (
            _float_or_none(item.get("latitude")),
            _float_or_none(item.get("longitude")),
        )
    else:
        return None
    if lat is None or lon is None:
        return None
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None
    return lat, lon

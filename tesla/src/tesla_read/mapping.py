"""Map Tesla Fleet API payloads to plain dicts."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

MILES_TO_KM = 1.609344

_DRIVE_LOG_KEYS = (
    "vin",
    "display_name",
    "odometer_km",
    "latitude",
    "longitude",
    "shift_state",
    "speed",
    "recorded_at",
)


def parse_vehicle_list(payload: dict) -> list[dict]:
    """Normalize GET /api/1/vehicles response."""
    raw = payload.get("response") or []
    items: list[dict] = []
    for row in raw:
        items.append(
            {
                "id": str(row.get("id") or ""),
                "vin": str(row.get("vin") or ""),
                "display_name": str(row.get("display_name") or ""),
                "state": str(row.get("state") or ""),
            }
        )
    return items


def parse_vehicle_data(payload: dict) -> dict:
    """Normalize GET /api/1/vehicles/{vin}/vehicle_data response (odometer in km)."""
    response = payload.get("response") or {}
    drive = response.get("drive_state") or {}
    vehicle = response.get("vehicle_state") or {}
    charge = response.get("charge_state") or {}

    odometer_miles = vehicle.get("odometer")
    odometer_km: float | None
    if odometer_miles is None:
        odometer_km = None
    else:
        odometer_km = float(odometer_miles) * MILES_TO_KM

    return {
        "vin": str(response.get("vin") or ""),
        "display_name": str(response.get("display_name") or ""),
        "odometer_km": odometer_km,
        "latitude": _float_or_none(drive.get("latitude")),
        "longitude": _float_or_none(drive.get("longitude")),
        "heading": _float_or_none(drive.get("heading")),
        "shift_state": drive.get("shift_state"),
        "speed": _float_or_none(drive.get("speed")),
        "battery_level": _int_or_none(charge.get("battery_level")),
        "charging_state": charge.get("charging_state"),
        "locked": bool(vehicle["locked"]) if "locked" in vehicle else False,
        "recorded_at": _timestamp_iso(drive.get("timestamp")),
    }


def drive_log_fields(parsed: dict) -> dict:
    """Subset of parsed vehicle_data for a drive-log snapshot."""
    return {key: parsed.get(key) for key in _DRIVE_LOG_KEYS}


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    return float(value)


def _int_or_none(value: Any) -> int | None:
    if value is None:
        return None
    return int(value)


def _timestamp_iso(value: Any) -> str | None:
    if value is None:
        return None
    try:
        ms = int(value)
    except (TypeError, ValueError):
        return None
    return datetime.fromtimestamp(ms / 1000.0, tz=UTC).isoformat()

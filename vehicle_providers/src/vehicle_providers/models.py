"""Unified provider models for vehicle data."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class VehicleItem:
    provider: str
    vin: str
    id: str
    display_name: str = ""
    state: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class VehicleDataItem:
    provider: str
    vin: str
    display_name: str = ""
    odometer_km: float | None = None
    latitude: float | None = None
    longitude: float | None = None
    heading: float | None = None
    shift_state: str | None = None
    speed: float | None = None
    battery_level: int | None = None
    charging_state: str | None = None
    locked: bool | None = None
    recorded_at: str | None = None
    raw: dict | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class DriveLogSnapshotItem:
    provider: str
    vin: str
    display_name: str = ""
    odometer_km: float | None = None
    latitude: float | None = None
    longitude: float | None = None
    recorded_at: str | None = None
    shift_state: str | None = None
    speed: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)

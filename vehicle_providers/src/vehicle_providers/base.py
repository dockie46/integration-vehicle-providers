"""Vehicle provider protocol and discovery hooks."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from .models import DriveLogSnapshotItem, VehicleDataItem, VehicleItem


class VehicleProvider(Protocol):
    @property
    def name(self) -> str: ...

    def list_vehicles(self, limit: int | None = None) -> list[VehicleItem]: ...

    def read_vehicle(self, vin: str) -> VehicleDataItem: ...

    def read_drive_log_snapshot(self, vin: str) -> DriveLogSnapshotItem: ...


class VehicleProviderType(Protocol):
    name: str

    @classmethod
    def available(cls, root: Path) -> bool: ...

    @classmethod
    def create(cls, root: Path) -> VehicleProvider: ...

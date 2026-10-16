"""Vehicle provider protocol and discovery hooks."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Protocol, runtime_checkable

from .models import (
    DriveItem,
    DriveLogSnapshotItem,
    PathPoint,
    VehicleDataItem,
    VehicleItem,
)


class UnsupportedCapabilityError(RuntimeError):
    """The selected provider(s) do not support the requested capability."""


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


@runtime_checkable
class DriveHistoryProvider(Protocol):
    def list_drives(
        self,
        vin: str,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[DriveItem]: ...


@runtime_checkable
class TripPathProvider(Protocol):
    def get_path(
        self,
        vin: str,
        since: datetime,
        until: datetime,
    ) -> list[PathPoint]: ...

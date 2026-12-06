"""Factory / registry over configured vehicle providers."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from .base import (
    DriveHistoryProvider,
    TripPathProvider,
    UnsupportedCapabilityError,
    VehicleProvider,
)
from .catalog import PROVIDER_TYPES
from .models import (
    DriveItem,
    DriveLogSnapshotItem,
    PathPoint,
    VehicleDataItem,
    VehicleItem,
)


class VehicleProviders:
    """Load N vehicle integrations and read across a subset of them.

    Example::

        p = VehicleProviders.discover()
        vehicles = p.list_vehicles("tesla", limit=50)
        snap = p.read_drive_log_snapshot(vin, "tesla")
    """

    def __init__(self, providers: dict[str, VehicleProvider]) -> None:
        self._providers = dict(providers)

    @classmethod
    def discover(
        cls,
        *,
        root: Path | None = None,
        providers: list[str] | tuple[str, ...] | None = None,
    ) -> VehicleProviders:
        base = root or Path.cwd()
        wanted = providers
        if wanted is None:
            raw = (os.environ.get("VEHICLE_PROVIDERS") or "").strip()
            if raw:
                wanted = tuple(part.strip() for part in raw.split(",") if part.strip())

        loaded: dict[str, VehicleProvider] = {}
        for provider_type in PROVIDER_TYPES:
            if wanted is not None and provider_type.name not in wanted:
                continue
            if provider_type.available(base):
                loaded[provider_type.name] = provider_type.create(base)
        return cls(loaded)

    @property
    def names(self) -> list[str]:
        return list(self._providers)

    def get(self, name: str) -> VehicleProvider:
        try:
            return self._providers[name]
        except KeyError as exc:
            raise KeyError(f"Unknown provider {name!r}. Loaded: {self.names}") from exc

    def _selected(self, names: tuple[str, ...]) -> list[VehicleProvider]:
        if not self._providers:
            raise RuntimeError(
                "No vehicle providers loaded. Add credentials/tesla.json, "
                "credentials/tessie.json or TESLA_*/TESSIE_API_TOKEN env."
            )
        if not names:
            return list(self._providers.values())
        return [self.get(name) for name in names]

    def list_vehicles(
        self, *provider_names: str, limit: int | None = 50
    ) -> list[VehicleItem]:
        items: list[VehicleItem] = []
        for provider in self._selected(provider_names):
            items.extend(provider.list_vehicles(limit=limit))
        return items

    def read_vehicle(self, vin: str, *provider_names: str) -> VehicleDataItem:
        """Read full vehicle data via the first selected provider."""
        provider = self._selected(provider_names)[0]
        return provider.read_vehicle(vin)

    def read_drive_log_snapshot(
        self, vin: str, *provider_names: str
    ) -> DriveLogSnapshotItem:
        """Read drive-log snapshot via the first selected provider."""
        provider = self._selected(provider_names)[0]
        return provider.read_drive_log_snapshot(vin)

    def list_drives(
        self,
        vin: str,
        *provider_names: str,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[DriveItem]:
        """List drives via the first selected provider that supports drive history."""
        for provider in self._selected(provider_names):
            if isinstance(provider, DriveHistoryProvider):
                return provider.list_drives(vin, since=since, until=until)
        raise UnsupportedCapabilityError(
            "No selected provider supports drive history "
            f"(loaded: {', '.join(self.names) or '-'})"
        )

    def get_path(
        self,
        vin: str,
        *provider_names: str,
        since: datetime,
        until: datetime,
    ) -> list[PathPoint]:
        """Get the GPS route of a window via the first provider that supports it."""
        for provider in self._selected(provider_names):
            if isinstance(provider, TripPathProvider):
                return provider.get_path(vin, since, until)
        raise UnsupportedCapabilityError(
            "No selected provider supports trip path "
            f"(loaded: {', '.join(self.names) or '-'})"
        )

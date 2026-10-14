"""Registered vehicle provider types."""

from __future__ import annotations

from .base import VehicleProviderType
from .tesla_provider import TeslaProvider

PROVIDER_TYPES: tuple[type[VehicleProviderType], ...] = (TeslaProvider,)

"""Registered vehicle provider types."""

from __future__ import annotations

from .base import VehicleProviderType
from .tesla_provider import TeslaProvider
from .tessie_provider import TessieProvider

PROVIDER_TYPES: tuple[type[VehicleProviderType], ...] = (TeslaProvider, TessieProvider)

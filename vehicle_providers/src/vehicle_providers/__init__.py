"""Vehicle provider factory (Tesla, Tessie, …)."""

from .base import UnsupportedCapabilityError
from .models import (
    DriveItem,
    DriveLogSnapshotItem,
    PathPoint,
    VehicleDataItem,
    VehicleItem,
)
from .registry import VehicleProviders

__all__ = [
    "DriveItem",
    "DriveLogSnapshotItem",
    "PathPoint",
    "UnsupportedCapabilityError",
    "VehicleDataItem",
    "VehicleItem",
    "VehicleProviders",
]

__version__ = "0.1.0"

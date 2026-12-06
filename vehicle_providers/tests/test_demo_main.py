"""Tests for the root demo script (main.py) using a fake provider set."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from tessie_read.client import TessieVehicleInactiveError

from vehicle_providers.models import DriveItem, DriveLogSnapshotItem, VehicleItem

_MAIN_PATH = Path(__file__).resolve().parents[2] / "main.py"
_spec = importlib.util.spec_from_file_location("demo_main", _MAIN_PATH)
assert _spec and _spec.loader
demo_main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(demo_main)

INACTIVE_VIN = "VIN_INACTIVE"
ACTIVE_VIN = "VIN_ACTIVE"


class _FakeProviders:
    names = ["tessie"]

    def __init__(self) -> None:
        self.snapshot_calls: list[tuple] = []
        self.drive_calls: list[tuple] = []

    def list_vehicles(self, limit: int | None = None) -> list[VehicleItem]:
        return [
            VehicleItem(
                provider="tessie",
                vin=INACTIVE_VIN,
                id="1",
                state="inactive",
                active=False,
            ),
            VehicleItem(
                provider="tessie", vin=ACTIVE_VIN, id="2", state="online", active=True
            ),
        ]

    def read_drive_log_snapshot(self, vin: str, *names: str) -> DriveLogSnapshotItem:
        self.snapshot_calls.append((vin, names))
        if vin == INACTIVE_VIN:
            raise TessieVehicleInactiveError("vehicle is inactive in Tessie (no data)")
        return DriveLogSnapshotItem(provider="tessie", vin=vin, odometer_km=1234.5)

    def list_drives(self, vin: str, *names: str) -> list[DriveItem]:
        self.drive_calls.append((vin, names))
        # Tessie returns newest first.
        dates = [
            "2026-10-16T08:00:00+00:00",
            "2026-10-15T08:00:00+00:00",
            "2026-10-14T08:00:00+00:00",
            "2026-10-13T08:00:00+00:00",
        ]
        return [
            DriveItem(
                provider="tessie",
                vin=vin,
                external_id=f"d{i}",
                started_at=started,
                distance_km=float(10 + i),
                start_location=f"A{i}",
                end_location=f"B{i}",
            )
            for i, started in enumerate(dates)
        ]


def test_main_uses_active_vehicle_and_prints_three_newest_in_order(
    monkeypatch, capsys
) -> None:
    fake = _FakeProviders()
    monkeypatch.setattr(
        demo_main.VehicleProviders, "discover", staticmethod(lambda **kw: fake)
    )

    assert demo_main.main() == 0

    assert fake.snapshot_calls == [(ACTIVE_VIN, ("tessie",))]
    assert fake.drive_calls == [(ACTIVE_VIN, ("tessie",))]
    out = capsys.readouterr().out
    lines = out.splitlines()
    drive_lines = lines[lines.index(f"=== Last drives ({ACTIVE_VIN}) ===") + 1 :]
    assert [line.split()[0] for line in drive_lines] == [
        "2026-10-14T08:00:00+00:00",
        "2026-10-15T08:00:00+00:00",
        "2026-10-16T08:00:00+00:00",
    ]

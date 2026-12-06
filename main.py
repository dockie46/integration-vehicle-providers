"""Demo: list vehicles, print a drive-log snapshot and recent drives."""

from __future__ import annotations

import sys
from pathlib import Path

from tessie_read.client import TessieApiError

from vehicle_providers import UnsupportedCapabilityError, VehicleProviders

ROOT = Path(__file__).resolve().parent


def _print_snapshot(providers: VehicleProviders, vin: str, provider: str) -> None:
    print(flush=True)
    print(f"=== Drive-log snapshot ({vin}) ===", flush=True)
    try:
        snap = providers.read_drive_log_snapshot(vin, provider)
    except TessieApiError as exc:
        print(f"(skipped: {type(exc).__name__}: {exc})", flush=True)
        return
    print(
        f"odometer_km={snap.odometer_km}  lat={snap.latitude}  lon={snap.longitude}  "
        f"shift={snap.shift_state}  at={snap.recorded_at}",
        flush=True,
    )


def _print_last_drives(providers: VehicleProviders, vin: str, provider: str) -> None:
    print(flush=True)
    print(f"=== Last drives ({vin}) ===", flush=True)
    try:
        drives = providers.list_drives(vin, provider)
    except UnsupportedCapabilityError as exc:
        print(f"(skipped: {exc})", flush=True)
        return
    except TessieApiError as exc:
        print(f"(skipped: {type(exc).__name__}: {exc})", flush=True)
        return
    # Tessie returns newest first; show the three most recent in chronological order.
    recent = sorted(drives, key=lambda d: d.started_at or "")[-3:]
    for d in recent:
        print(
            f"{d.started_at}  {d.distance_km} km  "
            f"{d.start_location} -> {d.end_location}",
            flush=True,
        )


def main() -> int:
    providers = VehicleProviders.discover(root=ROOT)
    if not providers.names:
        print(
            "No vehicle providers. Add credentials/tesla.json or set "
            "TESLA_CLIENT_ID / TESLA_CLIENT_SECRET / TESLA_REFRESH_TOKEN, "
            "or add credentials/tessie.json or set TESSIE_API_TOKEN.",
            file=sys.stderr,
        )
        return 1

    print(f"Loaded: {', '.join(providers.names)}", flush=True)
    vehicles = providers.list_vehicles(limit=20)
    print(f"=== Vehicles ({len(vehicles)}) ===", flush=True)
    for i, v in enumerate(vehicles, start=1):
        print(
            f"{i:2}. [{v.provider}] {v.display_name or '-'}  "
            f"vin={v.vin}  state={v.state}",
            flush=True,
        )

    if not vehicles:
        return 0

    # Tessie flags vehicles inactive in Tessie (no data); Tesla leaves active=None.
    usable = [v for v in vehicles if v.active is not False]
    if not usable:
        print(
            "No active vehicles: skipping snapshot and drives.",
            file=sys.stderr,
            flush=True,
        )
        return 0

    vin = usable[0].vin
    provider = usable[0].provider
    _print_snapshot(providers, vin, provider)
    _print_last_drives(providers, vin, provider)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Demo: list vehicles, print a drive-log snapshot and recent drives."""

from __future__ import annotations

import sys
from pathlib import Path

from vehicle_providers import UnsupportedCapabilityError, VehicleProviders

ROOT = Path(__file__).resolve().parent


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

    vin = vehicles[0].vin
    print(flush=True)
    print(f"=== Drive-log snapshot ({vin}) ===", flush=True)
    snap = providers.read_drive_log_snapshot(vin)
    print(
        f"odometer_km={snap.odometer_km}  lat={snap.latitude}  lon={snap.longitude}  "
        f"shift={snap.shift_state}  at={snap.recorded_at}",
        flush=True,
    )

    print(flush=True)
    print(f"=== Last drives ({vin}) ===", flush=True)
    try:
        drives = providers.list_drives(vin)
    except UnsupportedCapabilityError as exc:
        print(f"(skipped: {exc})", flush=True)
        return 0
    for d in drives[-3:]:
        print(
            f"{d.started_at}  {d.distance_km} km  "
            f"{d.start_location} -> {d.end_location}",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

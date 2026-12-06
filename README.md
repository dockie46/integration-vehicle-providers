# integration-vehicle-providers

Vehicle integration library — **Tesla** (Fleet API) and **Tessie**, more providers later.

Same pattern as [integration-tools](https://github.com/dockie46/integration-tools) /
[integration-erp-providers](https://github.com/dockie46/integration-erp-providers).

```sh
make init
uv run python main.py
make test
```

```
integration-vehicle-providers/
  tesla/                 # Fleet API client (tesla-read)
  tessie/                # Tessie API client (tessie-read)
  vehicle_providers/     # VehicleProviders factory
  credentials/           # secrets — never commit
  main.py
```

## API

```python
from vehicle_providers import VehicleProviders

p = VehicleProviders.discover()
vehicles = p.list_vehicles("tesla", limit=50)
data = p.read_vehicle(vin, "tesla")
snap = p.read_drive_log_snapshot(vin, "tesla")
```

Drive history (trips) for providers that support it (Tessie):

```python
from datetime import datetime, timezone

drives = p.list_drives(vin, "tessie", since=datetime(2026, 10, 1, tzinfo=timezone.utc))
for d in drives:
    print(d.started_at, d.distance_km, d.start_location, "->", d.end_location)
```

`DriveItem` fields: provider, vin, external_id, started_at, ended_at,
start_odometer_km, end_odometer_km, distance_km, start_location, end_location,
and start/end latitude/longitude. Tesla has no drive history in the Fleet API, so
`list_drives` on Tesla raises `UnsupportedCapabilityError`
(`from vehicle_providers import UnsupportedCapabilityError`). Omit the provider name
and the first loaded provider that supports drive history is used. Drives come back
newest first.

GPS route of a time window (Tessie only; Tesla raises `UnsupportedCapabilityError`):

```python
points = p.get_path(vin, "tessie", since=start, until=end)  # tz-aware datetimes
for pt in points:
    print(pt.latitude, pt.longitude)
```

`get_path` returns ordered `PathPoint(latitude, longitude)` items. `since` and `until`
must be timezone-aware. The Tessie client simplifies the path by default
(`simplify=True`).

Errors from Tessie are `TessieVehicleInactiveError` (Tessie has no data for the vehicle),
`TessieAuthError` and the base `TessieApiError`, all importable from
`tessie_read.client`. Any failure talking to or parsing Tessie surfaces as one of them.

For per-tenant tokens (no credentials file) build the registry explicitly:

```python
from vehicle_providers import VehicleProviders
from vehicle_providers.tessie_provider import TessieProvider

p = VehicleProviders({"tessie": TessieProvider.from_token(token)})
```

`DriveLogSnapshotItem` fields for a driving log (*kniha jízd*): vin, display_name,
odometer_km, latitude, longitude, recorded_at, shift_state, speed.

## Credentials

`credentials/tesla.json` (gitignored):

```json
{
  "client_id": "…",
  "client_secret": "…",
  "refresh_token": "…",
  "audience": "https://fleet-api.prd.eu.vn.cloud.tesla.com"
}
```

Or env: `TESLA_CLIENT_ID`, `TESLA_CLIENT_SECRET`, `TESLA_REFRESH_TOKEN`
(+ optional `TESLA_AUDIENCE`, `TESLA_TOKEN_URL`).

Obtain a refresh token via the separate `tesla-fleet-oauth-poc` (browser OAuth).
This library refreshes access tokens in memory only (does not rewrite `tesla.json`).
If Tesla rotates the refresh token, the new value is kept on the live `TeslaClient`
(`client.refresh_token`) for that process — persist it yourself if you need the next run.

## Tessie

Tessie is a third-party API over Tesla vehicles and returns drive history.

`credentials/tessie.json` (gitignored):

```json
{
  "api_token": "…"
}
```

Or env: `TESSIE_API_TOKEN`.

Apps that resolve secrets themselves can skip discovery and build the provider from a
token directly: `TessieProvider.from_token(token)`, imported from
`vehicle_providers.tessie_provider`.

Restrict which providers load with `VEHICLE_PROVIDERS=tessie` (comma-separated).

## Design

See `docs/superpowers/specs/2026-10-14-integration-vehicle-providers-design.md`.

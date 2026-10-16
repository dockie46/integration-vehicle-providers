# Tessie provider + drive history — design

Date: 2026-10-16
Status: draft for review

## Goal

Add **Tessie** as a second vehicle provider and expose **drive history**
(`list_drives`) through the unified `vehicle_providers` interface, so that
Vehicle.Fleets can build a *kniha jízd* from real trips.

Tesla Fleet API has no trip history (only current state), so drive history is a
capability only some providers have. Tessie records drives from Fleet Telemetry
and serves them via `GET /{vin}/drives`.

## Non-goals

- Tesla `list_drives` (not possible with Fleet API).
- Fleet Telemetry server, polling, writes/commands.
- Secrets storage. The library receives a ready token; resolving it from AWS
  Secrets Manager is the consumer's job (see Vehicle.Fleets spec).

## Changes

### 1. New package `tessie/` (`tessie_read`)

Same layout as `tesla/` (`pyproject.toml`, `src/tessie_read`, `tests`, fixtures).

- `TessieClient(api_token, *, transport=None)` on `httpx`, base URL
  `https://api.tessie.com`, `Authorization: Bearer <token>`.
  - `list_vehicles(limit=None)` — `GET /vehicles?only_active=false`.
  - `get_state(vin)` — vehicle state for `read_vehicle`.
  - `list_drives(vin, since=None, until=None, limit=None)` — `GET /{vin}/drives`
    with `from`/`to` (unix seconds).
- `mapping.py` normalises payloads to plain dicts. Odometer from Tessie/Tesla
  state is in **miles** (convert to km); drive `started_at`/`ended_at` are
  unix **seconds** (convert to ISO-8601 UTC); request drives with `distance_format=km` so `odometer_distance` is already km
- Errors: `TessieAuthError` (401/403, e.g. "Vehicle is not active" handled
  separately as `TessieVehicleInactiveError`), `TessieApiError` otherwise.
- Tests use `httpx.MockTransport` + recorded fixtures. No network in tests.

### 2. `vehicle_providers`

- `VehicleItem` gains `active: bool | None = None` (Tessie `is_active`; `None` for Tesla).
- `models.py`: new frozen dataclass `DriveItem`
  (`provider, vin, external_id, started_at, ended_at, start_odometer_km,
  end_odometer_km, distance_km, start_location, end_location, start_lat,
  start_lon, end_lat, end_lon`, all optional except provider/vin/external_id).
- `base.py`: new protocol `DriveHistoryProvider` with
  `list_drives(vin, since, until) -> list[DriveItem]`. **Not** added to
  `VehicleProvider`, so `TeslaProvider` stays valid.
- `tessie_provider.py`: `TessieProvider` implements `VehicleProvider` and
  `DriveHistoryProvider`.
  - `from_token(token)` classmethod (no file/env lookup) — used by Vehicle.Fleets.
  - `available(root)` / `create(root)` for `discover()`:
    `credentials/tessie.json` (`{"api_token": "..."}`) or `TESSIE_API_TOKEN`.
- `catalog.py`: register `TessieProvider`.
- `registry.py`: `VehicleProviders.list_drives(vin, *provider_names, since, until)`;
  raises a clear `NotImplementedError`-style error when the selected provider has
  no drive-history capability.
- `VehicleProviders(providers: dict)` constructor already allows building an
  instance from explicit providers; document that as the supported path for
  per-tenant tokens.

### 3. Demo / docs

- `main.py` and `README.md`: add Tessie credentials and a `list_drives` example.
- `.gitignore` already covers `credentials/`.

## Error handling

- Inactive vehicle (Tessie has no data) → `TessieVehicleInactiveError`, distinct
  from auth errors so the consumer can show "Tessie has no data for this car".
- Invalid/expired token → `TessieAuthError`.
- Tokens are never logged or included in exception messages.

## Testing

- Unit tests for client, mapping, provider, registry capability check.
- One manual smoke check against a real token via `main.py`, token passed via
  env, not committed.

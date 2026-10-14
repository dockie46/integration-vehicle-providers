# integration-vehicle-providers — design

Date: 2026-10-14  
Status: draft for review

## Goal

Python library (uv workspace) that wraps vehicle vendor APIs behind a shared factory, same pattern as `integration-tools` and `integration-erp-providers`.

First provider: **Tesla Fleet API**. First use case: read enough vehicle data to later build a driving log (*kniha jízd*) after syncing into a consumer-owned DB.

**Out of scope for this repo:** product app, Company Platform module, OAuth browser UI, DB schema/sync, paid API call orchestration beyond what the library client does when invoked.

Auth bootstrap stays in `tesla-fleet-oauth-poc` (or equivalent). This library consumes stored credentials (refresh token) and refreshes access tokens itself.

## Architecture

```
integration-vehicle-providers/
  tesla/                  # workspace: tesla-read → tesla_read
  vehicle_providers/      # workspace: integration-vehicle-providers → vehicle_providers
  credentials/            # gitignored secrets
  main.py                 # thin demo CLI
  Makefile, pyproject.toml, ruff.toml, .tool-versions
```

Dependency flow: root workspace → factory package → `tesla-read` client.

Consumers (future Platform Lambda, local sync script, etc.) depend on `vehicle_providers` only.

## Factory API

```python
from vehicle_providers import VehicleProviders

p = VehicleProviders.discover()           # or discover(root=Path(...))
p.names                                   # e.g. ["tesla"]
vehicles = p.list_vehicles(limit=50)
vehicles = p.list_vehicles("tesla", limit=50)
data = p.read_vehicle(vin, "tesla")
snap = p.read_drive_log_snapshot(vin, "tesla")
```

Env filter (optional): `VEHICLE_PROVIDERS=tesla` (comma-separated), same idea as `ERP_PROVIDERS` / `PROVIDERS`.

### Protocol

```python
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
```

`read_drive_log_snapshot` may call the same Fleet endpoint as `read_vehicle` and map a subset; adapters may share one HTTP fetch internally. No requirement for a second network round-trip.

## Models

Frozen dataclasses with `slots=True`, `provider: str`, and `to_dict()`.

### VehicleItem

From `GET /api/1/vehicles` (list, cheap relative to full vehicle_data):

| Field | Notes |
|-------|--------|
| provider | e.g. `"tesla"` |
| vin | primary key for later calls |
| id | vendor vehicle id (string) |
| display_name | user-facing name |
| state | online / asleep / offline / … |

### VehicleDataItem

From `GET /api/1/vehicles/{vin}/vehicle_data` (normalized; optional raw for debugging):

| Field | Source (Tesla) |
|-------|----------------|
| provider, vin, display_name | response / vehicle_state |
| odometer_km | vehicle_state.odometer (miles → km in adapter) |
| latitude, longitude, heading | drive_state |
| shift_state | drive_state (P/D/R/N or None) |
| speed | drive_state |
| battery_level | charge_state |
| charging_state | charge_state |
| locked | vehicle_state |
| recorded_at | best-effort timestamp (API/clock); ISO UTC string or datetime |
| raw | optional `dict` of vendor payload; default omit or empty for normal use |

Units: **odometer always km** in the unified model. Document Tesla miles conversion in the adapter.

### DriveLogSnapshotItem

Subset intended for start/end of a trip record (consumer stores two snapshots and derives distance/route later):

| Field | Notes |
|-------|--------|
| provider, vin, display_name | |
| odometer_km | |
| latitude, longitude | |
| recorded_at | |
| shift_state, speed | optional context (parked vs moving) |

No trip history API in v1. No purpose/driver fields (those are product/DB concerns).

## Tesla client (`tesla_read`)

### Credentials

File: `credentials/tesla.json` (gitignored), or env fallback `TESLA_*`.

```json
{
  "client_id": "…",
  "client_secret": "…",
  "refresh_token": "…",
  "audience": "https://fleet-api.prd.eu.vn.cloud.tesla.com",
  "access_token": "",
  "expires_at": null
}
```

- `audience`: Fleet API base URL for the account region (EU default for this project’s expected use).
- Optional cached `access_token` / `expires_at`: client refreshes when missing/expired and may rewrite the file if writable (same spirit as Google token cache in integration-tools). If rewrite is undesirable, keep refresh in memory only — prefer **in-memory refresh for v1**, optional file update later.

Also accept env: `TESLA_CLIENT_ID`, `TESLA_CLIENT_SECRET`, `TESLA_REFRESH_TOKEN`, `TESLA_AUDIENCE`.

### HTTP surface (v1)

| Method | Endpoint | Role |
|--------|----------|------|
| token refresh | Tesla token URL (client credentials + refresh_token grant as Fleet docs require) | before API calls |
| list | `GET {audience}/api/1/vehicles` | `list_vehicles` |
| data | `GET {audience}/api/1/vehicles/{vin}/vehicle_data` | `read_vehicle` / snapshot |
| wake | `POST …/wake_up` | only when vehicle_data returns asleep/408-style failure |

No vehicle commands (lock, software update, etc.) in v1.

Scopes expected on the stored token: at least `openid offline_access vehicle_device_data`.

### Errors

- Missing credentials → `available()` false; `discover()` skips provider.
- HTTP/API failures → raise clear exceptions (custom or `httpx` wrapped); do not swallow.
- Wake retries: bounded (e.g. one wake + one retry), then fail.

## Tooling

Match ERP sibling:

- Python ≥ 3.11, uv workspace, hatchling packages
- `Makefile`: `init`, `test`, `clean`
- ruff, pytest under `tesla/tests` and `vehicle_providers/tests`
- Root `main.py`: discover → print vehicles → optional snapshot for first VIN if any

## Testing

- Unit tests for model mapping (miles→km, drive_log extract) with fixture JSON payloads (no live Tesla).
- Fake provider in factory tests (catalog registration / discover filter).
- Live calls: manual via `main.py` with real credentials; not required in CI.

## Extensibility

Later providers (another OEM) implement `VehicleProvider` + one catalog line. Protocol stays domain-shaped (vehicles / snapshots), not Tesla-shaped.

Later product work (outside this repo):

1. Sync snapshots into own DB on a schedule (minimize Fleet spend).
2. Drive *kniha jízd* from DB diffs.
3. Company Platform: catalog entry + Lambda importing this library.

## Non-goals (explicit)

- FastAPI / HTML OAuth app
- Partner account registration helper
- Historical trip import from Tesla
- Persistence layer
- Billing / rate-limit policy (caller’s job)

## Open points (decided for v1)

| Topic | Decision |
|-------|----------|
| Repo name | `integration-vehicle-providers` |
| Package import | `vehicle_providers` / PyPI name `integration-vehicle-providers` |
| First vendor | Tesla only |
| App / Platform | deferred |
| Drive log | snapshot fields only |
| Token file rewrite | in-memory refresh in v1 |

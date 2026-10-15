# Tessie Provider + Drive History Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Tessie as a second vehicle provider and expose drive history (`list_drives`) through the unified `vehicle_providers` interface.

**Architecture:** New workspace package `tessie/` (`tessie_read`, an `httpx` client + mapping, same layout as `tesla/`). `vehicle_providers` gets a `TessieProvider` adapter, a `DriveItem` model, an optional `DriveHistoryProvider` protocol (Tesla does not implement it) and `VehicleProviders.list_drives`. The library never talks to a secrets store; consumers pass a ready token via `TessieProvider.from_token`.

**Tech Stack:** Python >= 3.11, httpx, pytest (`httpx.MockTransport`), ruff, uv workspace.

**Spec:** `docs/superpowers/specs/2026-10-16-tessie-provider-design.md`

## Global Constraints

- Python `>=3.11`; ruff rules `E,F,I,UP,B` (`ruff.toml`); `from __future__ import annotations` in every module.
- No network in tests: every HTTP call goes through `httpx.MockTransport` with fixtures from `tessie/tests/fixtures/`.
- Test file basenames must be unique across the workspace (no `__init__.py` in test dirs): use `test_tessie_*.py`, never `test_client.py` / `test_mapping.py`.
- Tessie base URL `https://api.tessie.com`, header `Authorization: Bearer <token>`.
- Drives are requested with `distance_format=km`; `started_at`/`ended_at` are unix **seconds** -> ISO-8601 UTC. `vehicle_state.odometer` from `/state` is in **miles** -> km (`* 1.609344`).
- Tokens must never appear in exception messages, `repr`, or logs.
- `credentials/` stays gitignored; the real token is only passed through env (`TESSIE_API_TOKEN`) for the manual smoke check, never written to a file in git.
- `TeslaProvider` must keep satisfying `VehicleProvider` unchanged (drive history is a separate optional protocol).

## Live API facts (verified 2026-10-16 against a real account)

- `GET /vehicles?only_active=false` -> `{"results": [{"vin", "is_active", "last_state": {"display_name", "state", "vehicle_id", ...}, ...}]}`.
- `GET /{vin}/drives?distance_format=km` -> `{"results": [{"id", "started_at", "ended_at", "starting_location", "starting_latitude", "starting_longitude", "starting_odometer", "ending_location", "ending_latitude", "ending_longitude", "ending_odometer", "odometer_distance", ...}]}`. **No pagination**: one car returned all 3084 drives without `limit`; `limit=N` truncates.
- `GET /{vin}/state?use_cache=true` -> Tesla-style unwrapped payload (`vehicle_state.odometer` in miles, `drive_state`, `charge_state`, `display_name`, `vin`).
- Invalid token -> HTTP 401. Inactive vehicle (e.g. `fleet_telemetry_config`) -> HTTP 403 with `{"error": "Vehicle is not active"}`. A drives request for an inactive vehicle returns `{"results": []}`.

## Review Focus

- Naive `datetime` passed as `since`/`until` -> `ValueError` (never silently interpreted as local time) — Task 2.
- 401 (bad token) vs 403 "Vehicle is not active" are different exceptions — Task 2.
- Drive row without `id` is skipped; null odometer/coords map to `None` without crashing — Task 1.
- Empty `{"results": []}` for vehicles and drives -> `[]` — Task 1.
- Token never appears in `str(exc)` or `repr(client)` — Task 2.
- A 3000-row drives payload maps correctly and quickly (no per-row network or quadratic work) — Task 1.
- `VehicleProviders.list_drives` with only Tesla loaded raises a clear `UnsupportedCapabilityError`, not `AttributeError` — Task 3.

## File Structure

```
tessie/                                   NEW workspace package
  pyproject.toml
  src/tessie_read/__init__.py             exports
  src/tessie_read/auth.py                 load_api_token(path|None)
  src/tessie_read/mapping.py              payload -> plain dicts
  src/tessie_read/client.py               TessieClient + errors
  tests/fixtures/{vehicles_list,drives,state}.json
  tests/test_tessie_mapping.py
  tests/test_tessie_auth.py
  tests/test_tessie_client.py
vehicle_providers/src/vehicle_providers/
  models.py                               + DriveItem, VehicleItem.active
  base.py                                 + DriveHistoryProvider, UnsupportedCapabilityError
  tessie_provider.py                      NEW
  catalog.py                              + TessieProvider
  registry.py                             + list_drives
  __init__.py                             exports
vehicle_providers/tests/test_tessie_provider.py   NEW
vehicle_providers/tests/test_providers.py         + list_drives tests
pyproject.toml (root)                     workspace member, source, pytest paths
vehicle_providers/pyproject.toml          + tessie-read dependency
main.py, README.md                        demo + docs
```

---

### Task 1: `tessie_read` package scaffold, fixtures and mapping

**Files:**
- Create: `tessie/pyproject.toml`
- Create: `tessie/src/tessie_read/__init__.py` (placeholder docstring only for now)
- Create: `tessie/src/tessie_read/mapping.py`
- Create: `tessie/tests/fixtures/vehicles_list.json`, `drives.json`, `state.json`
- Create: `tessie/tests/test_tessie_mapping.py`
- Modify: `pyproject.toml` (root)

**Interfaces:**
- Produces (`tessie_read.mapping`):
  - `parse_vehicle_list(payload: dict) -> list[dict]` — each dict: `id: str, vin: str, display_name: str, state: str, active: bool`
  - `parse_vehicle_state(payload: dict) -> dict` — keys: `vin, display_name, odometer_km, latitude, longitude, heading, shift_state, speed, battery_level, charging_state, locked, recorded_at`
  - `parse_drives(payload: dict) -> list[dict]` — each dict: `external_id: str, started_at: str|None, ended_at: str|None, start_odometer_km, end_odometer_km, distance_km, start_location, end_location, start_lat, start_lon, end_lat, end_lon`
  - `MILES_TO_KM = 1.609344`

- [ ] **Step 1: Create package files and register the workspace member**

`tessie/pyproject.toml`:

```toml
[project]
name = "tessie-read"
version = "0.1.0"
description = "Tessie API read client (vehicles, state, drives)."
requires-python = ">=3.11"
license = { text = "MIT" }
dependencies = [
    "httpx>=0.27,<1",
]

[build-system]
requires = [
    "hatchling",
]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/tessie_read"]
```

`tessie/src/tessie_read/__init__.py`:

```python
"""Tessie API read client."""
```

Root `pyproject.toml` — apply these three edits:

```toml
# [tool.uv.workspace] members
members = [
    "tesla",
    "tessie",
    "vehicle_providers",
]

# [tool.uv.sources]
tesla-read = { workspace = true }
tessie-read = { workspace = true }
integration-vehicle-providers = { workspace = true }

# [tool.pytest.ini_options]
testpaths = [
    "tesla/tests",
    "tessie/tests",
    "vehicle_providers/tests",
]
pythonpath = [
    "tesla/src",
    "tessie/src",
    "vehicle_providers/src",
]
```

- [ ] **Step 2: Create sanitized fixtures**

`tessie/tests/fixtures/vehicles_list.json` (fake VINs, one active, one inactive):

```json
{
  "results": [
    {
      "vin": "XP7YGCEK0TB000001",
      "is_active": true,
      "uses_fleet_telemetry": true,
      "last_drive_created_at": 1792074447,
      "last_state": {
        "id": 1001,
        "vehicle_id": 2001,
        "display_name": "Red",
        "state": "online",
        "vehicle_state": {"odometer": 25335.752292}
      }
    },
    {
      "vin": "XP7YGCEK0TB000002",
      "is_active": false,
      "uses_fleet_telemetry": true,
      "last_drive_created_at": null,
      "last_state": {
        "id": 1002,
        "vehicle_id": 2002,
        "display_name": "",
        "state": "online",
        "vehicle_state": {"odometer": 0}
      }
    }
  ]
}
```

`tessie/tests/fixtures/drives.json`:

```json
{
  "results": [
    {
      "id": 443642887,
      "started_at": 1792070650,
      "ended_at": 1792074387,
      "starting_location": "Home",
      "starting_latitude": 50.0,
      "starting_longitude": 14.0,
      "starting_odometer": 40685.19,
      "ending_location": "Office",
      "ending_latitude": 50.1,
      "ending_longitude": 14.1,
      "ending_odometer": 40773.84,
      "odometer_distance": 88.64
    },
    {
      "id": 443600001,
      "started_at": 1792000000,
      "ended_at": 1792000600,
      "starting_location": null,
      "starting_latitude": null,
      "starting_longitude": null,
      "starting_odometer": null,
      "ending_location": null,
      "ending_latitude": null,
      "ending_longitude": null,
      "ending_odometer": null,
      "odometer_distance": null
    },
    {
      "started_at": 1791000000,
      "ended_at": 1791000100,
      "odometer_distance": 1.0
    }
  ]
}
```

`tessie/tests/fixtures/state.json`:

```json
{
  "vin": "XP7YGCEK0TB000001",
  "display_name": "Red",
  "state": "online",
  "vehicle_state": {"odometer": 1000.0, "locked": true},
  "drive_state": {
    "latitude": 50.0,
    "longitude": 14.0,
    "heading": 90,
    "shift_state": "P",
    "speed": null,
    "timestamp": 1792104635803
  },
  "charge_state": {"battery_level": 65, "charging_state": "Disconnected"}
}
```

- [ ] **Step 3: Write the failing tests**

`tessie/tests/test_tessie_mapping.py`:

```python
"""Unit tests for tessie_read.mapping."""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path

from tessie_read.mapping import (
    MILES_TO_KM,
    parse_drives,
    parse_vehicle_list,
    parse_vehicle_state,
)

FIX = Path(__file__).parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIX / name).read_text())


def test_parse_vehicle_list_maps_active_flag_and_name() -> None:
    items = parse_vehicle_list(_load("vehicles_list.json"))
    assert [i["vin"] for i in items] == ["XP7YGCEK0TB000001", "XP7YGCEK0TB000002"]
    assert items[0] == {
        "id": "2001",
        "vin": "XP7YGCEK0TB000001",
        "display_name": "Red",
        "state": "online",
        "active": True,
    }
    assert items[1]["active"] is False
    assert items[1]["display_name"] == ""


def test_parse_vehicle_list_empty_results() -> None:
    assert parse_vehicle_list({"results": []}) == []
    assert parse_vehicle_list({}) == []


def test_parse_drives_maps_fields_and_iso_utc() -> None:
    drives = parse_drives(_load("drives.json"))
    first = drives[0]
    assert first["external_id"] == "443642887"
    assert first["started_at"] == datetime.fromtimestamp(1792070650, tz=UTC).isoformat()
    assert first["start_odometer_km"] == 40685.19
    assert first["end_odometer_km"] == 40773.84
    assert first["distance_km"] == 88.64
    assert first["start_location"] == "Home"
    assert (first["end_lat"], first["end_lon"]) == (50.1, 14.1)


def test_parse_drives_null_values_become_none_and_row_without_id_skipped() -> None:
    drives = parse_drives(_load("drives.json"))
    assert [d["external_id"] for d in drives] == ["443642887", "443600001"]
    second = drives[1]
    assert second["start_odometer_km"] is None
    assert second["distance_km"] is None
    assert second["start_lat"] is None


def test_parse_drives_empty_results() -> None:
    assert parse_drives({"results": []}) == []
    assert parse_drives({}) == []


def test_parse_drives_handles_three_thousand_rows_quickly() -> None:
    rows = [
        {
            "id": i,
            "started_at": 1792000000 + i,
            "ended_at": 1792000100 + i,
            "starting_odometer": float(i),
            "ending_odometer": float(i) + 1.0,
            "odometer_distance": 1.0,
        }
        for i in range(3084)
    ]
    t0 = time.perf_counter()
    drives = parse_drives({"results": rows})
    assert len(drives) == 3084
    assert drives[-1]["external_id"] == "3083"
    assert time.perf_counter() - t0 < 1.0


def test_parse_vehicle_state_converts_miles_to_km() -> None:
    parsed = parse_vehicle_state(_load("state.json"))
    assert abs(parsed["odometer_km"] - 1000.0 * MILES_TO_KM) < 1e-6
    assert parsed["vin"] == "XP7YGCEK0TB000001"
    assert parsed["shift_state"] == "P"
    assert parsed["battery_level"] == 65
    assert parsed["locked"] is True
    assert parsed["recorded_at"].endswith("+00:00")


def test_parse_vehicle_state_missing_sections() -> None:
    parsed = parse_vehicle_state({"vin": "V"})
    assert parsed["odometer_km"] is None
    assert parsed["shift_state"] is None
    assert parsed["locked"] is None
    assert parsed["recorded_at"] is None
```

- [ ] **Step 4: Run tests to verify they fail**

Run: `uv sync && uv run pytest tessie/tests/test_tessie_mapping.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'tessie_read.mapping'` (the `first["started_at"]` assertion is tightened in Step 6).

- [ ] **Step 5: Write the implementation**

`tessie/src/tessie_read/mapping.py`:

```python
"""Map Tessie API payloads to plain dicts."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

MILES_TO_KM = 1.609344


def parse_vehicle_list(payload: dict) -> list[dict]:
    """Normalize GET /vehicles."""
    items: list[dict] = []
    for row in payload.get("results") or []:
        last_state = row.get("last_state") or {}
        items.append(
            {
                "id": str(last_state.get("vehicle_id") or last_state.get("id") or ""),
                "vin": str(row.get("vin") or ""),
                "display_name": str(last_state.get("display_name") or ""),
                "state": str(last_state.get("state") or ""),
                "active": bool(row.get("is_active")),
            }
        )
    return items


def parse_vehicle_state(payload: dict) -> dict:
    """Normalize GET /{vin}/state (Tesla-style payload, odometer in miles)."""
    drive = payload.get("drive_state") or {}
    vehicle = payload.get("vehicle_state") or {}
    charge = payload.get("charge_state") or {}

    odometer_miles = vehicle.get("odometer")
    odometer_km = None if odometer_miles is None else float(odometer_miles) * MILES_TO_KM

    return {
        "vin": str(payload.get("vin") or ""),
        "display_name": str(payload.get("display_name") or ""),
        "odometer_km": odometer_km,
        "latitude": _float_or_none(drive.get("latitude")),
        "longitude": _float_or_none(drive.get("longitude")),
        "heading": _float_or_none(drive.get("heading")),
        "shift_state": drive.get("shift_state"),
        "speed": _float_or_none(drive.get("speed")),
        "battery_level": _int_or_none(charge.get("battery_level")),
        "charging_state": charge.get("charging_state"),
        "locked": bool(vehicle["locked"]) if "locked" in vehicle else None,
        "recorded_at": _ms_to_iso(drive.get("timestamp")),
    }


def parse_drives(payload: dict) -> list[dict]:
    """Normalize GET /{vin}/drives requested with distance_format=km."""
    drives: list[dict] = []
    for row in payload.get("results") or []:
        if row.get("id") is None:
            continue
        drives.append(
            {
                "external_id": str(row["id"]),
                "started_at": _seconds_to_iso(row.get("started_at")),
                "ended_at": _seconds_to_iso(row.get("ended_at")),
                "start_odometer_km": _float_or_none(row.get("starting_odometer")),
                "end_odometer_km": _float_or_none(row.get("ending_odometer")),
                "distance_km": _float_or_none(row.get("odometer_distance")),
                "start_location": row.get("starting_location"),
                "end_location": row.get("ending_location"),
                "start_lat": _float_or_none(row.get("starting_latitude")),
                "start_lon": _float_or_none(row.get("starting_longitude")),
                "end_lat": _float_or_none(row.get("ending_latitude")),
                "end_lon": _float_or_none(row.get("ending_longitude")),
            }
        )
    return drives


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    return float(value)


def _int_or_none(value: Any) -> int | None:
    if value is None:
        return None
    return int(value)


def _seconds_to_iso(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value), tz=UTC).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _ms_to_iso(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(int(value) / 1000.0, tz=UTC).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None
```

- [ ] **Step 6: Run tests**

Run: `uv run pytest tessie/tests/test_tessie_mapping.py -v`
Expected: PASS (8 tests).

- [ ] **Step 7: Lint and commit**

```bash
uv run ruff check tessie && uv run ruff format --check tessie
git add pyproject.toml tessie uv.lock
git commit -m "feat(tessie): add tessie_read package with payload mapping

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 2: `TessieClient`, credentials loader and errors

**Files:**
- Create: `tessie/src/tessie_read/auth.py`
- Create: `tessie/src/tessie_read/client.py`
- Modify: `tessie/src/tessie_read/__init__.py`
- Test: `tessie/tests/test_tessie_auth.py`, `tessie/tests/test_tessie_client.py`

**Interfaces:**
- Consumes: `parse_vehicle_list`, `parse_vehicle_state`, `parse_drives` from Task 1.
- Produces:
  - `tessie_read.auth.load_api_token(path: Path | None = None) -> str` (file `{"api_token": "..."}` or env `TESSIE_API_TOKEN`; raises `TessieAuthError`)
  - `tessie_read.client.TessieApiError(message, *, status_code: int | None = None)`; subclasses `TessieAuthError`, `TessieVehicleInactiveError`
  - `TessieClient(api_token: str, *, base_url: str = BASE_URL, transport: httpx.BaseTransport | None = None)`
    - `list_vehicles(limit: int | None = None) -> list[dict]`
    - `get_state(vin: str) -> dict`
    - `list_drives(vin: str, since: datetime | None = None, until: datetime | None = None, limit: int | None = None) -> list[dict]`
    - `close()`, context manager
  - `TessieAuthError` is defined in `tessie_read.client` and re-exported from `tessie_read.auth` import-free (auth imports it from client).

- [ ] **Step 1: Write the failing tests**

`tessie/tests/test_tessie_auth.py`:

```python
"""Unit tests for load_api_token."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tessie_read.auth import load_api_token
from tessie_read.client import TessieAuthError


def test_load_from_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TESSIE_API_TOKEN", raising=False)
    path = tmp_path / "tessie.json"
    path.write_text(json.dumps({"api_token": "  tok  "}))
    assert load_api_token(path) == "tok"


def test_load_from_env_when_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TESSIE_API_TOKEN", "envtok")
    assert load_api_token(tmp_path / "missing.json") == "envtok"
    assert load_api_token(None) == "envtok"


def test_missing_everywhere_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TESSIE_API_TOKEN", raising=False)
    with pytest.raises(TessieAuthError):
        load_api_token(None)


def test_file_without_token_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TESSIE_API_TOKEN", raising=False)
    path = tmp_path / "tessie.json"
    path.write_text(json.dumps({"api_token": ""}))
    with pytest.raises(TessieAuthError):
        load_api_token(path)
```

`tessie/tests/test_tessie_client.py`:

```python
"""Unit tests for TessieClient with httpx MockTransport."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from tessie_read.client import (
    TessieApiError,
    TessieAuthError,
    TessieClient,
    TessieVehicleInactiveError,
)

FIX = Path(__file__).parent / "fixtures"
SECRET = "super-secret-token"


def _fix(name: str) -> dict:
    return json.loads((FIX / name).read_text())


def _client(handler) -> TessieClient:
    return TessieClient(SECRET, transport=httpx.MockTransport(handler))


def test_list_vehicles_sends_bearer_and_only_active_false() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers["Authorization"]
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=_fix("vehicles_list.json"))

    items = _client(handler).list_vehicles()
    assert seen["auth"] == f"Bearer {SECRET}"
    assert seen["params"] == {"only_active": "false"}
    assert len(items) == 2


def test_list_vehicles_limit() -> None:
    client = _client(lambda r: httpx.Response(200, json=_fix("vehicles_list.json")))
    assert len(client.list_vehicles(limit=1)) == 1


def test_get_state_uses_cache() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=_fix("state.json"))

    parsed = _client(handler).get_state("VIN1")
    assert seen["path"] == "/VIN1/state"
    assert seen["params"] == {"use_cache": "true"}
    assert parsed["shift_state"] == "P"


def test_list_drives_params_km_and_unix_seconds() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=_fix("drives.json"))

    since = datetime(2026, 10, 1, tzinfo=UTC)
    until = datetime(2026, 10, 2, tzinfo=UTC)
    drives = _client(handler).list_drives("VIN1", since=since, until=until, limit=50)
    assert seen["path"] == "/VIN1/drives"
    assert seen["params"] == {
        "distance_format": "km",
        "from": str(int(since.timestamp())),
        "to": str(int(until.timestamp())),
        "limit": "50",
    }
    assert [d["external_id"] for d in drives] == ["443642887", "443600001"]


def test_list_drives_without_bounds_sends_only_distance_format() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json={"results": []})

    assert _client(handler).list_drives("VIN1") == []
    assert seen["params"] == {"distance_format": "km"}


def test_naive_datetime_rejected() -> None:
    client = _client(lambda r: httpx.Response(200, json={"results": []}))
    with pytest.raises(ValueError, match="timezone"):
        client.list_drives("VIN1", since=datetime(2026, 10, 1))


def test_401_is_auth_error_without_token_in_message() -> None:
    client = _client(lambda r: httpx.Response(401, json={"error": "bad token"}))
    with pytest.raises(TessieAuthError) as exc:
        client.list_vehicles()
    assert exc.value.status_code == 401
    assert SECRET not in str(exc.value)
    assert SECRET not in repr(client)


def test_403_not_active_is_inactive_error_not_auth_error() -> None:
    client = _client(
        lambda r: httpx.Response(403, json={"error": "Vehicle is not active"})
    )
    with pytest.raises(TessieVehicleInactiveError) as exc:
        client.get_state("VIN1")
    assert not isinstance(exc.value, TessieAuthError)
    assert exc.value.status_code == 403


def test_403_other_is_auth_error() -> None:
    client = _client(lambda r: httpx.Response(403, json={"error": "forbidden"}))
    with pytest.raises(TessieAuthError):
        client.list_vehicles()


def test_500_is_api_error() -> None:
    client = _client(lambda r: httpx.Response(500, text="boom"))
    with pytest.raises(TessieApiError) as exc:
        client.list_vehicles()
    assert exc.value.status_code == 500
    assert not isinstance(exc.value, TessieAuthError)


def test_empty_token_rejected() -> None:
    with pytest.raises(TessieAuthError):
        TessieClient("   ")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tessie/tests/test_tessie_auth.py tessie/tests/test_tessie_client.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'tessie_read.client'`.

- [ ] **Step 3: Write the implementation**

`tessie/src/tessie_read/client.py`:

```python
"""Tessie API HTTP client (vehicles, state, drives)."""

from __future__ import annotations

from datetime import datetime

import httpx

from .mapping import parse_drives, parse_vehicle_list, parse_vehicle_state

BASE_URL = "https://api.tessie.com"


class TessieApiError(RuntimeError):
    """Raised when a Tessie API call fails."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class TessieAuthError(TessieApiError):
    """Token missing, invalid, or not allowed."""


class TessieVehicleInactiveError(TessieApiError):
    """Tessie has no data for this vehicle (HTTP 403 'Vehicle is not active')."""


class TessieClient:
    """Sync Tessie client. The token is only held in the HTTP client headers."""

    def __init__(
        self,
        api_token: str,
        *,
        base_url: str = BASE_URL,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        token = (api_token or "").strip()
        if not token:
            raise TessieAuthError("Tessie API token is empty")
        self._http = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            transport=transport,
            timeout=60.0,
        )

    def __repr__(self) -> str:
        return "TessieClient(...)"

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> TessieClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def list_vehicles(self, limit: int | None = None) -> list[dict]:
        items = parse_vehicle_list(self._get("/vehicles", {"only_active": "false"}))
        return items[:limit] if limit is not None else items

    def get_state(self, vin: str) -> dict:
        return parse_vehicle_state(self._get(f"/{vin}/state", {"use_cache": "true"}))

    def list_drives(
        self,
        vin: str,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = None,
    ) -> list[dict]:
        params: dict[str, str] = {"distance_format": "km"}
        if since is not None:
            params["from"] = str(_unix_seconds(since))
        if until is not None:
            params["to"] = str(_unix_seconds(until))
        if limit is not None:
            params["limit"] = str(limit)
        return parse_drives(self._get(f"/{vin}/drives", params))

    def _get(self, path: str, params: dict[str, str]) -> dict:
        resp = self._http.get(path, params=params)
        if resp.status_code == 401:
            raise TessieAuthError("Tessie rejected the API token", status_code=401)
        if resp.status_code >= 400:
            message = _error_message(resp)
            if "not active" in message.lower():
                raise TessieVehicleInactiveError(
                    message or "Vehicle is not active", status_code=resp.status_code
                )
            if resp.status_code == 403:
                raise TessieAuthError(
                    "Tessie denied access (403)", status_code=resp.status_code
                )
            raise TessieApiError(
                f"Tessie request failed: {resp.status_code}",
                status_code=resp.status_code,
            )
        return resp.json()


def _unix_seconds(value: datetime) -> int:
    if value.tzinfo is None:
        raise ValueError("datetime must be timezone-aware (got naive datetime)")
    return int(value.timestamp())


def _error_message(resp: httpx.Response) -> str:
    try:
        data = resp.json()
    except ValueError:
        return ""
    if isinstance(data, dict):
        return str(data.get("error") or data.get("message") or "")
    return ""
```

`tessie/src/tessie_read/auth.py`:

```python
"""Tessie API token (file or environment)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from .client import TessieAuthError


def load_api_token(path: Path | None = None) -> str:
    """Load from credentials/tessie.json (``{"api_token": "..."}``) or TESSIE_API_TOKEN."""
    if path is not None and path.exists():
        data = json.loads(path.read_text())
        token = (data.get("api_token") or "").strip()
        if not token:
            raise TessieAuthError(f"{path.name} has no api_token")
        return token
    token = (os.environ.get("TESSIE_API_TOKEN") or "").strip()
    if not token:
        raise TessieAuthError(
            "Tessie token missing: add credentials/tessie.json or set TESSIE_API_TOKEN"
        )
    return token
```

`tessie/src/tessie_read/__init__.py`:

```python
"""Tessie API read client."""

from .auth import load_api_token
from .client import (
    TessieApiError,
    TessieAuthError,
    TessieClient,
    TessieVehicleInactiveError,
)

__all__ = [
    "TessieApiError",
    "TessieAuthError",
    "TessieClient",
    "TessieVehicleInactiveError",
    "load_api_token",
]

__version__ = "0.1.0"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tessie/tests -v`
Expected: PASS (all mapping, auth and client tests).

- [ ] **Step 5: Lint and commit**

```bash
uv run ruff check tessie && uv run ruff format --check tessie
git add tessie
git commit -m "feat(tessie): add TessieClient, token loader and typed errors

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 3: `vehicle_providers` — DriveItem, capability protocol, TessieProvider, registry

**Files:**
- Modify: `vehicle_providers/pyproject.toml`
- Modify: `vehicle_providers/src/vehicle_providers/models.py`
- Modify: `vehicle_providers/src/vehicle_providers/base.py`
- Create: `vehicle_providers/src/vehicle_providers/tessie_provider.py`
- Modify: `vehicle_providers/src/vehicle_providers/catalog.py`
- Modify: `vehicle_providers/src/vehicle_providers/registry.py`
- Modify: `vehicle_providers/src/vehicle_providers/__init__.py`
- Modify: `docs/superpowers/specs/2026-10-16-tessie-provider-design.md` (note `VehicleItem.active`)
- Test: `vehicle_providers/tests/test_tessie_provider.py`, `vehicle_providers/tests/test_providers.py`

**Interfaces:**
- Consumes: `TessieClient`, `load_api_token`, `TessieAuthError` (Task 2).
- Produces:
  - `models.VehicleItem` gains `active: bool | None = None` (appended last, default keeps Tesla code unchanged)
  - `models.DriveItem(provider, vin, external_id, started_at=None, ended_at=None, start_odometer_km=None, end_odometer_km=None, distance_km=None, start_location=None, end_location=None, start_lat=None, start_lon=None, end_lat=None, end_lon=None)` frozen/slots with `to_dict()`
  - `base.DriveHistoryProvider` (`@runtime_checkable` Protocol): `list_drives(self, vin: str, since: datetime | None = None, until: datetime | None = None) -> list[DriveItem]`
  - `base.UnsupportedCapabilityError(RuntimeError)`
  - `TessieProvider(client)`, `TessieProvider.from_token(token: str) -> TessieProvider`, `.available(root)`, `.create(root)`, `name = "tessie"`
  - `VehicleProviders.list_drives(vin: str, *provider_names: str, since=None, until=None) -> list[DriveItem]`

- [ ] **Step 1: Write the failing tests**

`vehicle_providers/tests/test_tessie_provider.py`:

```python
"""Unit tests for TessieProvider adapter."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tessie_read.client import TessieAuthError
from vehicle_providers.base import DriveHistoryProvider
from vehicle_providers.models import DriveItem
from vehicle_providers.tessie_provider import TessieProvider


class _FakeClient:
    def __init__(self) -> None:
        self.drive_calls: list[tuple] = []

    def list_vehicles(self, limit=None):
        return [
            {"id": "2001", "vin": "VIN1", "display_name": "Red", "state": "online", "active": True},
            {"id": "2002", "vin": "VIN2", "display_name": "", "state": "online", "active": False},
        ]

    def get_state(self, vin):
        return {
            "vin": vin,
            "display_name": "Red",
            "odometer_km": 10.0,
            "latitude": 1.0,
            "longitude": 2.0,
            "heading": None,
            "shift_state": "P",
            "speed": None,
            "battery_level": 50,
            "charging_state": "Disconnected",
            "locked": True,
            "recorded_at": "2026-10-16T00:00:00+00:00",
        }

    def list_drives(self, vin, since=None, until=None, limit=None):
        self.drive_calls.append((vin, since, until))
        return [
            {
                "external_id": "7",
                "started_at": "2026-10-16T08:00:00+00:00",
                "ended_at": "2026-10-16T08:30:00+00:00",
                "start_odometer_km": 100.0,
                "end_odometer_km": 112.5,
                "distance_km": 12.5,
                "start_location": "Home",
                "end_location": "Office",
                "start_lat": 1.0,
                "start_lon": 2.0,
                "end_lat": 3.0,
                "end_lon": 4.0,
            }
        ]


def test_list_vehicles_maps_active_flag() -> None:
    p = TessieProvider(_FakeClient())  # type: ignore[arg-type]
    items = p.list_vehicles()
    assert [i.provider for i in items] == ["tessie", "tessie"]
    assert [i.active for i in items] == [True, False]
    assert items[0].display_name == "Red"


def test_read_vehicle_and_snapshot() -> None:
    p = TessieProvider(_FakeClient())  # type: ignore[arg-type]
    data = p.read_vehicle("VIN1")
    assert data.provider == "tessie"
    assert data.odometer_km == 10.0
    snap = p.read_drive_log_snapshot("VIN1")
    assert snap.shift_state == "P"
    assert snap.provider == "tessie"


def test_list_drives_maps_to_drive_items_and_forwards_bounds() -> None:
    client = _FakeClient()
    p = TessieProvider(client)  # type: ignore[arg-type]
    since = datetime(2026, 10, 1, tzinfo=UTC)
    drives = p.list_drives("VIN1", since=since)
    assert drives == [
        DriveItem(
            provider="tessie",
            vin="VIN1",
            external_id="7",
            started_at="2026-10-16T08:00:00+00:00",
            ended_at="2026-10-16T08:30:00+00:00",
            start_odometer_km=100.0,
            end_odometer_km=112.5,
            distance_km=12.5,
            start_location="Home",
            end_location="Office",
            start_lat=1.0,
            start_lon=2.0,
            end_lat=3.0,
            end_lon=4.0,
        )
    ]
    assert client.drive_calls == [("VIN1", since, None)]


def test_tessie_provider_is_drive_history_provider() -> None:
    assert isinstance(TessieProvider(_FakeClient()), DriveHistoryProvider)  # type: ignore[arg-type]


def test_from_token_builds_provider() -> None:
    p = TessieProvider.from_token("tok")
    assert p.name == "tessie"


def test_from_token_empty_raises() -> None:
    with pytest.raises(TessieAuthError):
        TessieProvider.from_token("")


def test_available_and_create_from_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TESSIE_API_TOKEN", raising=False)
    assert TessieProvider.available(tmp_path) is False
    creds = tmp_path / "credentials"
    creds.mkdir()
    (creds / "tessie.json").write_text(json.dumps({"api_token": "tok"}))
    assert TessieProvider.available(tmp_path) is True
    assert TessieProvider.create(tmp_path).name == "tessie"


def test_available_from_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TESSIE_API_TOKEN", "tok")
    assert TessieProvider.available(tmp_path) is True


def test_available_false_for_broken_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TESSIE_API_TOKEN", raising=False)
    creds = tmp_path / "credentials"
    creds.mkdir()
    (creds / "tessie.json").write_text("{not json")
    assert TessieProvider.available(tmp_path) is False
```

Edit `vehicle_providers/tests/test_providers.py`: add `import pytest` and
`from vehicle_providers.base import UnsupportedCapabilityError` to the **top-level import block**
(sorted per ruff `I`), add `DriveItem` to the existing `from vehicle_providers.models import ...` line,
then append these tests at the end of the file:

```python
class _FakeTessie(_FakeTesla):
    name = "tessie"

    def list_drives(self, vin, since=None, until=None):
        return [DriveItem(provider="tessie", vin=vin, external_id="1")]


def test_list_drives_uses_first_capable_provider() -> None:
    p = VehicleProviders({"tesla": _FakeTesla(), "tessie": _FakeTessie()})  # type: ignore[arg-type]
    drives = p.list_drives("VIN1")
    assert [d.external_id for d in drives] == ["1"]


def test_list_drives_explicit_provider() -> None:
    p = VehicleProviders({"tesla": _FakeTesla(), "tessie": _FakeTessie()})  # type: ignore[arg-type]
    assert p.list_drives("VIN1", "tessie")[0].provider == "tessie"


def test_list_drives_unsupported_raises_clear_error() -> None:
    p = VehicleProviders({"tesla": _FakeTesla()})  # type: ignore[arg-type]
    with pytest.raises(UnsupportedCapabilityError, match="drive history"):
        p.list_drives("VIN1")
    with pytest.raises(UnsupportedCapabilityError):
        p.list_drives("VIN1", "tesla")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest vehicle_providers/tests -v`
Expected: FAIL — `ModuleNotFoundError: vehicle_providers.tessie_provider` / `ImportError: UnsupportedCapabilityError`.

- [ ] **Step 3: Implement models, base, provider, catalog, registry, exports**

`vehicle_providers/pyproject.toml` — dependencies:

```toml
dependencies = [
    "tesla-read",
    "tessie-read",
]
```

`models.py` — extend `VehicleItem` and add `DriveItem`:

```python
@dataclass(frozen=True, slots=True)
class VehicleItem:
    provider: str
    vin: str
    id: str
    display_name: str = ""
    state: str = ""
    active: bool | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class DriveItem:
    provider: str
    vin: str
    external_id: str
    started_at: str | None = None
    ended_at: str | None = None
    start_odometer_km: float | None = None
    end_odometer_km: float | None = None
    distance_km: float | None = None
    start_location: str | None = None
    end_location: str | None = None
    start_lat: float | None = None
    start_lon: float | None = None
    end_lat: float | None = None
    end_lon: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)
```

`base.py` — new imports and definitions (keep the existing two protocols):

```python
from datetime import datetime
from typing import Protocol, runtime_checkable

from .models import DriveItem, DriveLogSnapshotItem, VehicleDataItem, VehicleItem


class UnsupportedCapabilityError(RuntimeError):
    """The selected provider(s) do not support the requested capability."""


@runtime_checkable
class DriveHistoryProvider(Protocol):
    def list_drives(
        self,
        vin: str,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[DriveItem]: ...
```

`tessie_provider.py`:

```python
"""Tessie vehicle provider adapter."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from tessie_read import TessieClient, load_api_token
from tessie_read.client import TessieAuthError

from .models import DriveItem, DriveLogSnapshotItem, VehicleDataItem, VehicleItem


class TessieProvider:
    name = "tessie"

    def __init__(self, client: TessieClient) -> None:
        self._client = client

    @classmethod
    def from_token(cls, token: str) -> TessieProvider:
        """Build from a ready token (used by apps that resolve it from a secrets store)."""
        return cls(TessieClient(token))

    @classmethod
    def available(cls, root: Path) -> bool:
        try:
            load_api_token(root / "credentials" / "tessie.json")
            return True
        except (TessieAuthError, ValueError, OSError):
            return False

    @classmethod
    def create(cls, root: Path) -> TessieProvider:
        return cls.from_token(load_api_token(root / "credentials" / "tessie.json"))

    def list_vehicles(self, limit: int | None = None) -> list[VehicleItem]:
        return [
            VehicleItem(
                provider=self.name,
                vin=row.get("vin") or "",
                id=str(row.get("id") or ""),
                display_name=row.get("display_name") or "",
                state=row.get("state") or "",
                active=row.get("active"),
            )
            for row in self._client.list_vehicles(limit=limit)
        ]

    def read_vehicle(self, vin: str) -> VehicleDataItem:
        row = self._client.get_state(vin)
        return VehicleDataItem(
            provider=self.name,
            vin=row.get("vin") or vin,
            display_name=row.get("display_name") or "",
            odometer_km=row.get("odometer_km"),
            latitude=row.get("latitude"),
            longitude=row.get("longitude"),
            heading=row.get("heading"),
            shift_state=row.get("shift_state"),
            speed=row.get("speed"),
            battery_level=row.get("battery_level"),
            charging_state=row.get("charging_state"),
            locked=row.get("locked"),
            recorded_at=row.get("recorded_at"),
        )

    def read_drive_log_snapshot(self, vin: str) -> DriveLogSnapshotItem:
        data = self.read_vehicle(vin)
        return DriveLogSnapshotItem(
            provider=data.provider,
            vin=data.vin,
            display_name=data.display_name,
            odometer_km=data.odometer_km,
            latitude=data.latitude,
            longitude=data.longitude,
            recorded_at=data.recorded_at,
            shift_state=data.shift_state,
            speed=data.speed,
        )

    def list_drives(
        self,
        vin: str,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> list[DriveItem]:
        return [
            DriveItem(provider=self.name, vin=vin, **row)
            for row in self._client.list_drives(vin, since=since, until=until)
        ]
```

`catalog.py`:

```python
from .tesla_provider import TeslaProvider
from .tessie_provider import TessieProvider

PROVIDER_TYPES: tuple[type[VehicleProviderType], ...] = (TeslaProvider, TessieProvider)
```

`registry.py` — add imports `from datetime import datetime`, `from .base import DriveHistoryProvider, UnsupportedCapabilityError, VehicleProvider`, `DriveItem` from models, and this method on `VehicleProviders`:

```python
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
```

Also update the `RuntimeError` text in `_selected` to `"Add credentials/tesla.json, credentials/tessie.json or TESLA_*/TESSIE_API_TOKEN env."`.

`__init__.py`:

```python
from .base import UnsupportedCapabilityError
from .models import DriveItem, DriveLogSnapshotItem, VehicleDataItem, VehicleItem
from .registry import VehicleProviders

__all__ = [
    "DriveItem",
    "DriveLogSnapshotItem",
    "UnsupportedCapabilityError",
    "VehicleDataItem",
    "VehicleItem",
    "VehicleProviders",
]
```

Spec note (`docs/superpowers/specs/2026-10-16-tessie-provider-design.md`, section "2. `vehicle_providers`"): add a bullet `- \`VehicleItem\` gains \`active: bool | None = None\` (Tessie \`is_active\`; \`None\` for Tesla).`

- [ ] **Step 4: Run the full suite**

Run: `uv sync && uv run pytest -v`
Expected: PASS — including the pre-existing Tesla tests (regression check for `VehicleItem` default).

- [ ] **Step 5: Lint and commit**

```bash
uv run ruff check . && uv run ruff format --check tessie vehicle_providers
git add vehicle_providers pyproject.toml uv.lock docs
git commit -m "feat(vehicle_providers): add TessieProvider and drive history capability

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Demo CLI, README and manual smoke check

**Files:**
- Modify: `main.py`
- Modify: `README.md`

**Interfaces:**
- Consumes: `VehicleProviders.list_drives`, `UnsupportedCapabilityError` (Task 3).

- [ ] **Step 1: Extend `main.py`**

After the snapshot print, append:

```python
    print(flush=True)
    print(f"=== Last drives ({vin}) ===", flush=True)
    try:
        drives = providers.list_drives(vin)
    except UnsupportedCapabilityError as exc:
        print(f"(skipped: {exc})", flush=True)
        return 0
    for d in drives[-3:]:
        print(
            f"{d.started_at}  {d.distance_km} km  {d.start_location} -> {d.end_location}",
            flush=True,
        )
```

and the import `from vehicle_providers import UnsupportedCapabilityError, VehicleProviders`. Update the "No vehicle providers" message to mention `credentials/tessie.json` / `TESSIE_API_TOKEN`.

- [ ] **Step 2: Update `README.md`**

Document: Tessie provider, `credentials/tessie.json` (`{"api_token": "..."}`) or `TESSIE_API_TOKEN`, `list_drives` example, the note that Tesla has no drive history, and `TessieProvider.from_token(token)` for apps that resolve secrets themselves. Add `tessie/` to the layout block.

- [ ] **Step 3: Manual smoke check (token via env only)**

Run: `TESSIE_API_TOKEN=<token from the user, never committed> VEHICLE_PROVIDERS=tessie uv run python main.py`
Expected: `Loaded: tessie`, a vehicle list including active/inactive cars, and last drives for the first vehicle (if the first vehicle is inactive, drives print nothing, which is correct). Do not paste the token into any file or commit message.

- [ ] **Step 4: Full test run and commit**

```bash
uv run pytest && uv run ruff check .
git add main.py README.md
git commit -m "docs: demo and README for Tessie provider and drive history

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

## Self-review (spec coverage)

- New `tessie/` package (client, mapping, errors, fixtures, no-network tests): Tasks 1-2.
- `distance_format=km`, unix seconds -> ISO, miles -> km for `/state`: Tasks 1-2.
- `DriveItem`, optional `DriveHistoryProvider`, `TessieProvider` with `from_token`/`available`/`create`, catalog, `VehicleProviders.list_drives` with clear unsupported error: Task 3.
- Inactive vs auth errors distinct; tokens not in messages: Task 2.
- `main.py`/README: Task 4. `.gitignore` already covers `credentials/`.
- Spec addition not in the original spec: `VehicleItem.active` (needed so Vehicle.Fleets can store `provider_active`); recorded in the spec in Task 3.

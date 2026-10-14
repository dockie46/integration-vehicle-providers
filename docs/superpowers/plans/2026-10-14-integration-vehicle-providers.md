# integration-vehicle-providers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a uv-workspace Python library with `VehicleProviders` factory and a Tesla Fleet read client (`list_vehicles`, `read_vehicle`, `read_drive_log_snapshot`).

**Architecture:** Mirror `integration-erp-providers`: workspace root → `vehicle_providers` factory package → `tesla-read` HTTP client. Credentials from `credentials/tesla.json` or `TESLA_*` env. In-memory access-token refresh only. No app, DB, or Platform code.

**Tech Stack:** Python ≥ 3.11, uv, hatchling, httpx, pytest, ruff

**Spec:** `docs/superpowers/specs/2026-10-14-integration-vehicle-providers-design.md`

## Global Constraints

- Python `>=3.11`; match sibling `.tool-versions` (`python 3.11.9`, `uv 0.9.4`) unless local asdf differs — use whatever `uv` resolves.
- Package names: PyPI `tesla-read` / import `tesla_read`; PyPI `integration-vehicle-providers` / import `vehicle_providers`.
- Odometer in unified models is always **km** (convert Tesla miles × 1.609344).
- No vehicle commands in v1 (no lock/update/schedule).
- Token refresh is **in-memory only** (do not rewrite credentials file).
- Browser OAuth / partner registration stay outside this repo.
- Secrets under `credentials/` are gitignored; commit `credentials/.gitkeep` only.
- Follow ERP sibling layout and Makefile targets: `init`, `test`, `clean`.

## Review Focus

- Missing/partial credentials → `TeslaProvider.available` is False; `discover()` skips Tesla (no crash).
- Expired access token → client refreshes once via `refresh_token` grant before retrying the API call.
- Asleep vehicle / HTTP 408 on `vehicle_data` → one `wake_up` + one retry, then raise.
- Tesla odometer in miles → `VehicleDataItem.odometer_km` and snapshot use km.
- Empty vehicle list → `list_vehicles` returns `[]`; `main.py` exits non-zero only when no providers loaded.

## File structure

```
integration-vehicle-providers/
  .gitignore
  .tool-versions
  ruff.toml
  Makefile
  README.md
  pyproject.toml                 # workspace root
  main.py
  credentials/.gitkeep
  tesla/
    pyproject.toml
    src/tesla_read/
      __init__.py
      auth.py                    # TeslaCredentials, load_credentials, TeslaAuthError
      client.py                  # TeslaClient: refresh, list, vehicle_data, wake
      mapping.py                 # parse list + vehicle_data → plain dicts / helpers
    tests/
      test_auth.py
      test_mapping.py
      test_client.py
      fixtures/vehicle_data.json
      fixtures/vehicles_list.json
  vehicle_providers/
    pyproject.toml
    src/vehicle_providers/
      __init__.py
      base.py
      models.py
      catalog.py
      registry.py
      tesla_provider.py
    tests/
      test_models.py
      test_providers.py
      test_tesla_provider.py
```

---

### Task 1: Workspace scaffolding

**Files:**
- Create: `.gitignore`, `.tool-versions`, `ruff.toml`, `Makefile`, `pyproject.toml`, `credentials/.gitkeep`, `README.md`
- Create: `tesla/pyproject.toml`, `tesla/src/tesla_read/__init__.py`
- Create: `vehicle_providers/pyproject.toml`, `vehicle_providers/src/vehicle_providers/__init__.py`

**Interfaces:**
- Consumes: none
- Produces: uv workspace that syncs; empty packages importable as `tesla_read` and `vehicle_providers`

- [ ] **Step 1: Write root tooling files**

`.gitignore` (same spirit as ERP):

```
.venv/
__pycache__/
*.pyc
*.egg-info/
.pytest_cache/
.ruff_cache/
build/
dist/
.DS_Store
.env

credentials/*
!credentials/.gitkeep
```

`.tool-versions`:

```
python 3.11.9
uv 0.9.4
```

`ruff.toml`:

```toml
target-version = "py311"

exclude = [".venv", ".git", "__pycache__", ".ruff_cache", "build", "dist"]

[lint]
select = ["E", "F", "I", "UP", "B"]

[lint.per-file-ignores]
"**/tests/**" = ["B011"]
```

`Makefile`:

```makefile
SHELL := /bin/bash

.PHONY: help init test clean

help:
	@echo "Targets: init, test, clean"

init:
	@uv sync
	@echo "Not active — run: source .venv/bin/activate"

test: init
	@uv run pytest

clean:
	@rm -rf .venv .ruff_cache .pytest_cache
	@find . -type d -name '__pycache__' -not -path './.git/*' -exec rm -rf {} + 2>/dev/null || true
```

Root `pyproject.toml`:

```toml
[project]
name = "integration-vehicle-providers-workspace"
version = "0.1.0"
description = "Vehicle integration tooling (Tesla, …)"
requires-python = ">=3.11"
dependencies = [
    "integration-vehicle-providers",
]

[dependency-groups]
dev = [
    "pytest>=8.0,<9",
    "ruff>=0.4,<0.5",
]

[tool.uv]
package = false
default-groups = [
    "dev",
]

[tool.uv.workspace]
members = [
    "tesla",
    "vehicle_providers",
]

[tool.uv.sources]
tesla-read = { workspace = true }
integration-vehicle-providers = { workspace = true }

[[tool.uv.index]]
name = "PyPI"
url = "https://pypi.org/simple/"
default = true

[tool.pytest.ini_options]
testpaths = [
    "tesla/tests",
    "vehicle_providers/tests",
]
pythonpath = [
    "tesla/src",
    "vehicle_providers/src",
]
```

`tesla/pyproject.toml`:

```toml
[project]
name = "tesla-read"
version = "0.1.0"
description = "Tesla Fleet API read client (vehicles, vehicle_data)."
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
packages = ["src/tesla_read"]
```

`vehicle_providers/pyproject.toml`:

```toml
[project]
name = "integration-vehicle-providers"
version = "0.1.0"
description = "Provider factory over vehicle integrations (Tesla, …)."
requires-python = ">=3.11"
license = { text = "MIT" }
dependencies = [
    "tesla-read",
]

[build-system]
requires = [
    "hatchling",
]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/vehicle_providers"]
```

Empty `__init__.py` files; `credentials/.gitkeep` empty file.

`README.md` skeleton:

```markdown
# integration-vehicle-providers

Vehicle integration library — **Tesla** first, more providers later.

Same pattern as integration-tools / integration-erp-providers.

```sh
make init
uv run python main.py
make test
```

See `docs/superpowers/specs/2026-10-14-integration-vehicle-providers-design.md`.
```

- [ ] **Step 2: Sync workspace**

Run: `cd /Users/patrikurban/Developer/GitHub/integration-vehicle-providers && make init`

Expected: `.venv` created, packages installed, no error.

- [ ] **Step 3: Commit**

```bash
git add .gitignore .tool-versions ruff.toml Makefile pyproject.toml README.md credentials/.gitkeep tesla/pyproject.toml tesla/src/tesla_read/__init__.py vehicle_providers/pyproject.toml vehicle_providers/src/vehicle_providers/__init__.py uv.lock
git commit -m "chore: scaffold uv workspace for vehicle providers"
```

---

### Task 2: Tesla credentials loader

**Files:**
- Create: `tesla/src/tesla_read/auth.py`
- Create: `tesla/tests/test_auth.py`
- Modify: `tesla/src/tesla_read/__init__.py`

**Interfaces:**
- Consumes: none
- Produces:
  - `class TeslaAuthError(RuntimeError)`
  - `@dataclass(frozen=True, slots=True) class TeslaCredentials` with fields: `client_id: str`, `client_secret: str`, `refresh_token: str`, `audience: str`, `token_url: str = "https://fleet-auth.prd.vn.cloud.tesla.com/oauth2/v3/token"`, `access_token: str = ""`, `expires_at: float | None = None`
  - `def load_credentials(path: Path | None = None) -> TeslaCredentials`
  - Default audience if missing: `https://fleet-api.prd.eu.vn.cloud.tesla.com`

- [ ] **Step 1: Write failing tests**

```python
# tesla/tests/test_auth.py
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tesla_read.auth import TeslaAuthError, load_credentials


def test_load_credentials_from_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TESLA_CLIENT_ID", raising=False)
    monkeypatch.delenv("TESLA_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("TESLA_REFRESH_TOKEN", raising=False)
    path = tmp_path / "tesla.json"
    path.write_text(
        json.dumps(
            {
                "client_id": "cid",
                "client_secret": "sec",
                "refresh_token": "rt",
                "audience": "https://fleet-api.prd.eu.vn.cloud.tesla.com",
            }
        )
    )
    creds = load_credentials(path)
    assert creds.client_id == "cid"
    assert creds.refresh_token == "rt"
    assert creds.audience.endswith("eu.vn.cloud.tesla.com")


def test_load_credentials_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TESLA_CLIENT_ID", "cid")
    monkeypatch.setenv("TESLA_CLIENT_SECRET", "sec")
    monkeypatch.setenv("TESLA_REFRESH_TOKEN", "rt")
    monkeypatch.setenv("TESLA_AUDIENCE", "https://fleet-api.prd.na.vn.cloud.tesla.com")
    creds = load_credentials(None)
    assert creds.client_id == "cid"
    assert "na.vn.cloud.tesla.com" in creds.audience


def test_load_credentials_missing_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TESLA_CLIENT_ID", raising=False)
    monkeypatch.delenv("TESLA_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("TESLA_REFRESH_TOKEN", raising=False)
    with pytest.raises(TeslaAuthError):
        load_credentials(None)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tesla/tests/test_auth.py -v`

Expected: FAIL (module / symbols missing)

- [ ] **Step 3: Implement `auth.py`**

```python
"""Tesla Fleet credentials (file or environment)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_AUDIENCE = "https://fleet-api.prd.eu.vn.cloud.tesla.com"
DEFAULT_TOKEN_URL = "https://fleet-auth.prd.vn.cloud.tesla.com/oauth2/v3/token"


class TeslaAuthError(RuntimeError):
    """Raised when Tesla credentials are missing or invalid."""


@dataclass(frozen=True, slots=True)
class TeslaCredentials:
    client_id: str
    client_secret: str
    refresh_token: str
    audience: str = DEFAULT_AUDIENCE
    token_url: str = DEFAULT_TOKEN_URL
    access_token: str = ""
    expires_at: float | None = None


def load_credentials(path: Path | None = None) -> TeslaCredentials:
    """Load from credentials/tesla.json or TESLA_* environment variables."""
    if path is not None and path.exists():
        data = json.loads(path.read_text())
        return TeslaCredentials(
            client_id=(data.get("client_id") or "").strip(),
            client_secret=(data.get("client_secret") or "").strip(),
            refresh_token=(data.get("refresh_token") or "").strip(),
            audience=(data.get("audience") or DEFAULT_AUDIENCE).strip(),
            token_url=(data.get("token_url") or DEFAULT_TOKEN_URL).strip(),
            access_token=(data.get("access_token") or "").strip(),
            expires_at=data.get("expires_at"),
        )

    creds = TeslaCredentials(
        client_id=(os.environ.get("TESLA_CLIENT_ID") or "").strip(),
        client_secret=(os.environ.get("TESLA_CLIENT_SECRET") or "").strip(),
        refresh_token=(os.environ.get("TESLA_REFRESH_TOKEN") or "").strip(),
        audience=(os.environ.get("TESLA_AUDIENCE") or DEFAULT_AUDIENCE).strip(),
        token_url=(os.environ.get("TESLA_TOKEN_URL") or DEFAULT_TOKEN_URL).strip(),
        access_token=(os.environ.get("TESLA_ACCESS_TOKEN") or "").strip(),
        expires_at=None,
    )
    if not (creds.client_id and creds.client_secret and creds.refresh_token):
        raise TeslaAuthError(
            "Tesla credentials missing.\n"
            "Set credentials/tesla.json or env "
            "TESLA_CLIENT_ID, TESLA_CLIENT_SECRET, TESLA_REFRESH_TOKEN."
        )
    return creds
```

Also require non-empty `client_id` / `client_secret` / `refresh_token` when loading from file (raise `TeslaAuthError` if blank).

Export from `__init__.py`: `TeslaCredentials`, `load_credentials`, `TeslaAuthError`.

- [ ] **Step 4: Run tests**

Run: `uv run pytest tesla/tests/test_auth.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add tesla/src/tesla_read/auth.py tesla/src/tesla_read/__init__.py tesla/tests/test_auth.py
git commit -m "feat(tesla-read): add credentials loader"
```

---

### Task 3: Mapping helpers (list + vehicle_data → fields)

**Files:**
- Create: `tesla/src/tesla_read/mapping.py`
- Create: `tesla/tests/test_mapping.py`
- Create: `tesla/tests/fixtures/vehicles_list.json`
- Create: `tesla/tests/fixtures/vehicle_data.json`

**Interfaces:**
- Consumes: none
- Produces:
  - `MILES_TO_KM = 1.609344`
  - `def parse_vehicle_list(payload: dict) -> list[dict]` — each dict: `id`, `vin`, `display_name`, `state`
  - `def parse_vehicle_data(payload: dict) -> dict` — keys: `vin`, `display_name`, `odometer_km`, `latitude`, `longitude`, `heading`, `shift_state`, `speed`, `battery_level`, `charging_state`, `locked`, `recorded_at` (UTC ISO string or `None`)
  - `def drive_log_fields(parsed: dict) -> dict` — subset keys for snapshot

- [ ] **Step 1: Add fixtures**

`vehicles_list.json`:

```json
{
  "response": [
    {
      "id": 1234567890,
      "vehicle_id": 111,
      "vin": "5YJ3E1EA0KF000001",
      "display_name": "Red",
      "state": "online"
    }
  ],
  "count": 1
}
```

`vehicle_data.json` (minimal Tesla-shaped):

```json
{
  "response": {
    "id": 1234567890,
    "vin": "5YJ3E1EA0KF000001",
    "display_name": "Red",
    "drive_state": {
      "latitude": 50.08,
      "longitude": 14.42,
      "heading": 90,
      "shift_state": "P",
      "speed": null
    },
    "vehicle_state": {
      "odometer": 1000.0,
      "locked": true
    },
    "charge_state": {
      "battery_level": 67,
      "charging_state": "Disconnected"
    }
  }
}
```

- [ ] **Step 2: Write failing tests**

```python
# tesla/tests/test_mapping.py
from __future__ import annotations

import json
from pathlib import Path

from tesla_read.mapping import drive_log_fields, parse_vehicle_data, parse_vehicle_list

FIX = Path(__file__).parent / "fixtures"


def test_parse_vehicle_list() -> None:
    payload = json.loads((FIX / "vehicles_list.json").read_text())
    items = parse_vehicle_list(payload)
    assert len(items) == 1
    assert items[0]["vin"] == "5YJ3E1EA0KF000001"
    assert items[0]["display_name"] == "Red"
    assert items[0]["state"] == "online"
    assert items[0]["id"] == "1234567890"


def test_parse_vehicle_data_converts_odometer_to_km() -> None:
    payload = json.loads((FIX / "vehicle_data.json").read_text())
    parsed = parse_vehicle_data(payload)
    assert parsed["vin"] == "5YJ3E1EA0KF000001"
    assert abs(parsed["odometer_km"] - 1609.344) < 0.01
    assert parsed["latitude"] == 50.08
    assert parsed["longitude"] == 14.42
    assert parsed["shift_state"] == "P"
    assert parsed["battery_level"] == 67
    assert parsed["locked"] is True


def test_drive_log_fields_subset() -> None:
    payload = json.loads((FIX / "vehicle_data.json").read_text())
    snap = drive_log_fields(parse_vehicle_data(payload))
    assert set(snap) >= {
        "vin",
        "display_name",
        "odometer_km",
        "latitude",
        "longitude",
        "shift_state",
        "speed",
        "recorded_at",
    }
    assert "battery_level" not in snap
```

- [ ] **Step 3: Run tests — expect FAIL**

Run: `uv run pytest tesla/tests/test_mapping.py -v`

- [ ] **Step 4: Implement `mapping.py`**

Parse `response` list/object; convert odometer miles→km; coerce `id` to `str`; treat missing nested keys as `None` / defaults (`locked=False`, empty strings where needed). For `recorded_at`, use `drive_state.timestamp` if present (ms → UTC ISO), else `None`.

- [ ] **Step 5: Run tests — expect PASS**

Run: `uv run pytest tesla/tests/test_mapping.py -v`

- [ ] **Step 6: Commit**

```bash
git add tesla/src/tesla_read/mapping.py tesla/tests/test_mapping.py tesla/tests/fixtures/
git commit -m "feat(tesla-read): map Fleet list and vehicle_data payloads"
```

---

### Task 4: Tesla HTTP client

**Files:**
- Create: `tesla/src/tesla_read/client.py`
- Create: `tesla/tests/test_client.py`
- Modify: `tesla/src/tesla_read/__init__.py`

**Interfaces:**
- Consumes: `TeslaCredentials`, `parse_vehicle_list`, `parse_vehicle_data`
- Produces:
  - `class TeslaApiError(RuntimeError)` with optional `status_code: int | None`
  - `class TeslaClient`:
    - `def __init__(self, credentials: TeslaCredentials, *, transport: httpx.BaseTransport | None = None) -> None`
    - `@classmethod def from_credentials(cls, credentials: TeslaCredentials) -> TeslaClient`
    - `def list_vehicles(self, limit: int | None = None) -> list[dict]`
    - `def get_vehicle_data(self, vin: str) -> dict`  # parsed via mapping
    - Internal: `_ensure_access_token()`, `_refresh_access_token()`, `_wake(vin)`, GET with Authorization bearer

Token refresh body (form):

```
grant_type=refresh_token
client_id=...
client_secret=...
refresh_token=...
```

Store new `access_token` and `expires_at = time.time() + expires_in - 60` on the **instance** (mutable state OK; credentials dataclass stays frozen — keep `_access_token` / `_expires_at` on client).

Wake behavior: if `vehicle_data` returns status 408 OR body indicates vehicle unavailable/asleep, `POST {audience}/api/1/vehicles/{vin}/wake_up`, sleep ~2s (injectable or skip sleep in tests via monkeypatch), retry GET once.

- [ ] **Step 1: Write failing tests with httpx MockTransport**

```python
# tesla/tests/test_client.py
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from tesla_read.auth import TeslaCredentials
from tesla_read.client import TeslaApiError, TeslaClient

FIX = Path(__file__).parent / "fixtures"


def _creds(**kwargs: object) -> TeslaCredentials:
    base = dict(
        client_id="cid",
        client_secret="sec",
        refresh_token="rt",
        audience="https://fleet-api.prd.eu.vn.cloud.tesla.com",
        token_url="https://fleet-auth.prd.vn.cloud.tesla.com/oauth2/v3/token",
        access_token="old",
        expires_at=0.0,  # force refresh
    )
    base.update(kwargs)
    return TeslaCredentials(**base)  # type: ignore[arg-type]


def test_list_vehicles_refreshes_token_then_lists() -> None:
    list_payload = json.loads((FIX / "vehicles_list.json").read_text())
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "new", "expires_in": 3600})
        if request.url.path.endswith("/vehicles"):
            assert request.headers["Authorization"] == "Bearer new"
            return httpx.Response(200, json=list_payload)
        return httpx.Response(404)

    client = TeslaClient(_creds(), transport=httpx.MockTransport(handler))
    items = client.list_vehicles()
    assert items[0]["vin"].startswith("5YJ")
    assert any("/token" in c for c in calls)


def test_get_vehicle_data_wakes_on_408() -> None:
    data_payload = json.loads((FIX / "vehicle_data.json").read_text())
    vin = "5YJ3E1EA0KF000001"
    state = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        if request.url.path.endswith("/wake_up"):
            return httpx.Response(200, json={"response": {"state": "online"}})
        if request.url.path.endswith("/vehicle_data"):
            state["n"] += 1
            if state["n"] == 1:
                return httpx.Response(408, json={"error": "vehicle unavailable"})
            return httpx.Response(200, json=data_payload)
        return httpx.Response(404)

    client = TeslaClient(
        _creds(access_token="tok", expires_at=9_999_999_999.0),
        transport=httpx.MockTransport(handler),
    )
    # Avoid real sleep in tests — monkeypatch in test file if client sleeps
    parsed = client.get_vehicle_data(vin)
    assert abs(parsed["odometer_km"] - 1609.344) < 0.01
    assert state["n"] == 2


def test_get_vehicle_data_raises_after_wake_fails() -> None:
    vin = "5YJ3E1EA0KF000001"

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        if request.url.path.endswith("/wake_up"):
            return httpx.Response(200, json={})
        if request.url.path.endswith("/vehicle_data"):
            return httpx.Response(408, json={"error": "still asleep"})
        return httpx.Response(404)

    client = TeslaClient(
        _creds(access_token="tok", expires_at=9_999_999_999.0),
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(TeslaApiError):
        client.get_vehicle_data(vin)
```

If the client sleeps after wake, add `monkeypatch.setattr("tesla_read.client.time.sleep", lambda _s: None)` in the wake tests.

- [ ] **Step 2: Run tests — expect FAIL**

Run: `uv run pytest tesla/tests/test_client.py -v`

- [ ] **Step 3: Implement `client.py`**

Use sync `httpx.Client` with optional `transport=`. Base URL = `credentials.audience`. Implement refresh, list, get_vehicle_data + wake retry as specified.

- [ ] **Step 4: Run tests — expect PASS**

Run: `uv run pytest tesla/tests/test_client.py -v`

- [ ] **Step 5: Export `TeslaClient`, `TeslaApiError` from package `__init__.py`**

- [ ] **Step 6: Commit**

```bash
git add tesla/src/tesla_read/client.py tesla/src/tesla_read/__init__.py tesla/tests/test_client.py
git commit -m "feat(tesla-read): Fleet list/vehicle_data client with refresh and wake"
```

---

### Task 5: Factory models + protocol

**Files:**
- Create: `vehicle_providers/src/vehicle_providers/models.py`
- Create: `vehicle_providers/src/vehicle_providers/base.py`
- Create: `vehicle_providers/tests/test_models.py`
- Modify: `vehicle_providers/src/vehicle_providers/__init__.py`

**Interfaces:**
- Consumes: none
- Produces models and protocols exactly as in the spec:

```python
@dataclass(frozen=True, slots=True)
class VehicleItem:
    provider: str
    vin: str
    id: str
    display_name: str = ""
    state: str = ""
    def to_dict(self) -> dict: ...

@dataclass(frozen=True, slots=True)
class VehicleDataItem:
    provider: str
    vin: str
    display_name: str = ""
    odometer_km: float | None = None
    latitude: float | None = None
    longitude: float | None = None
    heading: float | None = None
    shift_state: str | None = None
    speed: float | None = None
    battery_level: int | None = None
    charging_state: str | None = None
    locked: bool | None = None
    recorded_at: str | None = None
    raw: dict | None = None
    def to_dict(self) -> dict: ...

@dataclass(frozen=True, slots=True)
class DriveLogSnapshotItem:
    provider: str
    vin: str
    display_name: str = ""
    odometer_km: float | None = None
    latitude: float | None = None
    longitude: float | None = None
    recorded_at: str | None = None
    shift_state: str | None = None
    speed: float | None = None
    def to_dict(self) -> dict: ...
```

Protocol `VehicleProvider` / `VehicleProviderType` as in spec.

- [ ] **Step 1: Write failing model test**

```python
def test_vehicle_item_to_dict() -> None:
    item = VehicleItem(provider="tesla", vin="X", id="1", display_name="Red", state="online")
    assert item.to_dict()["vin"] == "X"
```

- [ ] **Step 2: Implement models + base; run tests; commit**

```bash
git commit -m "feat(vehicle_providers): add models and provider protocol"
```

---

### Task 6: Registry + fake provider tests

**Files:**
- Create: `vehicle_providers/src/vehicle_providers/registry.py`
- Create: `vehicle_providers/src/vehicle_providers/catalog.py` (initially empty tuple or placeholder — Tesla added in Task 7)
- Create: `vehicle_providers/tests/test_providers.py`
- Modify: `vehicle_providers/src/vehicle_providers/__init__.py`

**Interfaces:**
- Consumes: `VehicleProvider`, models
- Produces: `class VehicleProviders` with `discover`, `names`, `get`, `list_vehicles`, `read_vehicle`, `read_drive_log_snapshot` — same discover/filter pattern as `ErpProviders` (`VEHICLE_PROVIDERS` env).

```python
def list_vehicles(self, *provider_names: str, limit: int | None = 50) -> list[VehicleItem]: ...
def read_vehicle(self, vin: str, *provider_names: str) -> VehicleDataItem: ...
def read_drive_log_snapshot(self, vin: str, *provider_names: str) -> DriveLogSnapshotItem: ...
```

For `read_vehicle` / `read_drive_log_snapshot`: if multiple providers selected, try each until one succeeds without `KeyError`; if single provider named, use it; if none loaded raise `RuntimeError`. Simplest v1 rule matching ERP style: require exactly one provider when reading by VIN across factory — **use first selected provider** (document in docstring). Prefer calling `self._selected(provider_names)[0]`.

- [ ] **Step 1: Fake provider tests**

```python
class _FakeTesla:
    name = "tesla"

    def list_vehicles(self, limit: int | None = None) -> list[VehicleItem]:
        items = [VehicleItem(provider="tesla", vin="VIN1", id="1", display_name="Red", state="online")]
        return items[:limit] if limit is not None else items

    def read_vehicle(self, vin: str) -> VehicleDataItem:
        return VehicleDataItem(provider="tesla", vin=vin, odometer_km=100.0, latitude=1.0, longitude=2.0)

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


def test_list_and_snapshot() -> None:
    p = VehicleProviders({"tesla": _FakeTesla()})
    assert p.list_vehicles("tesla")[0].vin == "VIN1"
    snap = p.read_drive_log_snapshot("VIN1", "tesla")
    assert snap.odometer_km == 100.0
```

- [ ] **Step 2: Implement registry; `catalog.py` with `PROVIDER_TYPES: tuple = ()` temporarily; run tests; commit**

```bash
git commit -m "feat(vehicle_providers): add VehicleProviders factory"
```

---

### Task 7: TeslaProvider adapter

**Files:**
- Create: `vehicle_providers/src/vehicle_providers/tesla_provider.py`
- Create: `vehicle_providers/tests/test_tesla_provider.py`
- Modify: `vehicle_providers/src/vehicle_providers/catalog.py`
- Modify: `vehicle_providers/src/vehicle_providers/__init__.py`

**Interfaces:**
- Consumes: `tesla_read.TeslaClient`, `load_credentials`, `TeslaAuthError`, models
- Produces: `class TeslaProvider` with `name = "tesla"`, `available`, `create`, protocol methods mapping client dicts → models. `read_drive_log_snapshot` calls `read_vehicle` once and maps subset (single HTTP path).

`available(root)`: True if `root/credentials/tesla.json` exists **or** env credentials load without `TeslaAuthError`.

- [ ] **Step 1: Write adapter unit test with monkeypatched client**

Inject a fake client via constructor `TeslaProvider(client: TeslaClient)` for tests; `create` uses real `TeslaClient.from_credentials`.

```python
def test_tesla_provider_maps_list(monkeypatch) -> None:
    class _C:
        def list_vehicles(self, limit=None):
            return [{"id": "1", "vin": "VIN1", "display_name": "Red", "state": "online"}]

        def get_vehicle_data(self, vin: str):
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
                "recorded_at": None,
            }

    p = TeslaProvider(_C())  # type: ignore[arg-type]
    assert p.list_vehicles()[0].vin == "VIN1"
    assert p.read_drive_log_snapshot("VIN1").odometer_km == 10.0
```

- [ ] **Step 2: Implement adapter; register in catalog `PROVIDER_TYPES = (TeslaProvider,)`**

- [ ] **Step 3: Test `available` false without creds**

```python
def test_available_false_without_creds(tmp_path, monkeypatch):
    monkeypatch.delenv("TESLA_CLIENT_ID", raising=False)
    monkeypatch.delenv("TESLA_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("TESLA_REFRESH_TOKEN", raising=False)
    assert TeslaProvider.available(tmp_path) is False
```

- [ ] **Step 4: Run full suite; commit**

```bash
uv run pytest
git commit -m "feat(vehicle_providers): add TeslaProvider adapter"
```

---

### Task 8: Demo CLI + README finish

**Files:**
- Create: `main.py`
- Modify: `README.md`

**Interfaces:**
- Consumes: `VehicleProviders.discover`
- Produces: runnable demo

- [ ] **Step 1: Implement `main.py`**

```python
"""Demo: list Tesla vehicles and print a drive-log snapshot."""

from __future__ import annotations

import sys
from pathlib import Path

from vehicle_providers import VehicleProviders

ROOT = Path(__file__).resolve().parent


def main() -> int:
    providers = VehicleProviders.discover(root=ROOT)
    if not providers.names:
        print(
            "No vehicle providers. Add credentials/tesla.json or set "
            "TESLA_CLIENT_ID / TESLA_CLIENT_SECRET / TESLA_REFRESH_TOKEN.",
            file=sys.stderr,
        )
        return 1

    print(f"Loaded: {', '.join(providers.names)}", flush=True)
    vehicles = providers.list_vehicles(limit=20)
    print(f"=== Vehicles ({len(vehicles)}) ===", flush=True)
    for i, v in enumerate(vehicles, start=1):
        print(
            f"{i:2}. [{v.provider}] {v.display_name or '-'}  vin={v.vin}  state={v.state}",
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Expand README** with layout, API snippet, credentials JSON example (no real secrets), note that OAuth PoC is separate.

- [ ] **Step 3: `make test` must pass without credentials**

- [ ] **Step 4: Commit**

```bash
git add main.py README.md
git commit -m "docs: add demo CLI and README for vehicle providers"
```

---

## Self-review (plan vs spec)

| Spec requirement | Task |
|------------------|------|
| uv workspace + factory pattern | 1, 6 |
| `list_vehicles` / `read_vehicle` / `read_drive_log_snapshot` | 5–7 |
| Models + km odometer | 3, 5 |
| credentials file + env | 2 |
| refresh in-memory | 4 |
| wake on asleep/408 | 4 |
| no commands / no app / no DB | honored (out of scope) |
| main.py demo | 8 |
| unit tests with fixtures | 3, 4, 6, 7 |

No TBD placeholders. Types aligned across tasks (`TeslaClient.get_vehicle_data` → provider `read_vehicle` → `VehicleDataItem`).

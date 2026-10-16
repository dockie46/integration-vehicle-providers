# Tessie Trip Path (Map Route) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expose the GPS route of a time window (a trip) from Tessie through the unified provider interface so Vehicle.Fleets can draw it on a map.

**Architecture:** `tessie_read` gets `parse_path` + `TessieClient.get_path` over `GET /{vin}/path`. `vehicle_providers` gets a `PathPoint` model, an optional `TripPathProvider` capability protocol (Tesla does not implement it), `TessieProvider.get_path` and `VehicleProviders.get_path`. Same patterns and error contract as `list_drives`.

**Tech Stack:** Python >= 3.11, httpx (`MockTransport` in tests), pytest, ruff, uv workspace.

**Spec:** `docs/superpowers/specs/2026-10-16-tessie-provider-design.md` (this adds one capability; no spec change needed beyond the Vehicle.Fleets frontend spec amendment `Vehicle.Fleets/docs/superpowers/specs/2026-10-16-frontend-platform-alignment-design.md`, section "Map").

## Global Constraints

- Python `>=3.11`; ruff `E,F,I,UP,B` (88 cols; wrap as `ruff format` wants); `from __future__ import annotations`.
- No network in tests: `httpx.MockTransport` + fixtures in `tessie/tests/fixtures/`.
- Test file basenames unique across the workspace: add to the existing `test_tessie_*.py` files, never create `test_client.py` / `test_mapping.py`.
- Error contract (the consumer catches only these): every failure surfaces as `TessieApiError` / `TessieAuthError` / `TessieVehicleInactiveError`; bad payload shapes never escape as `AttributeError`/`ValueError`/`TypeError` (use the existing `_parse` wrapper).
- `since`/`until` are required and must be timezone-aware (naive -> `ValueError`, like `list_drives`); unix **seconds** on the wire.
- Tokens never in messages/repr/logs; the VIN is percent-encoded in the path (`quote(vin, safe="")`) like the other calls.
- `TeslaProvider` must keep satisfying `VehicleProvider` unchanged; path support is a separate optional protocol.
- Live API facts (verified 2026-10-16): `GET /{vin}/path?from=&to=` returns `{"results": ["50.43847,13.4", ...]}` (strings `"lat,lon"`) by default; with `details=true` items are objects with `latitude`, `longitude`, `timestamp`, `speed`, `heading`, `odometer`, `battery_level`, `autopilot`; `simplify` defaults to true (a 9-minute drive gave 19 points, 22 with `simplify=false`); `separate=true` returns an array of arrays. Without `from`/`to` it returns the last 30 days (we never omit them). An inactive vehicle behaves like the other endpoints (403 "Vehicle is not active").

## Review Focus

- Malformed point strings (`"abc"`, `"1,2,3"`, empty, `null`, numbers), out-of-range or non-finite coordinates (`"91,0"`, `"nan,1"`), and dict items missing coordinates are skipped, never raise — Task 1.
- Empty `{"results": []}` and a missing `results` key -> `[]` — Task 1.
- A 3000-point path parses fast and in order — Task 1.
- Naive `since`/`until` -> `ValueError`; a VIN like `a/b?c` is percent-encoded — Task 1.
- `VehicleProviders.get_path` with only Tesla loaded raises `UnsupportedCapabilityError`, not `AttributeError` — Task 2.
- `TessieProvider` is a `TripPathProvider`; `TeslaProvider` is not — Task 2.

## File Structure

```
tessie/src/tessie_read/mapping.py          + parse_path
tessie/src/tessie_read/client.py           + TessieClient.get_path
tessie/tests/fixtures/path.json            NEW
tessie/tests/test_tessie_mapping.py        + path tests
tessie/tests/test_tessie_client.py         + path tests
vehicle_providers/src/vehicle_providers/models.py          + PathPoint
vehicle_providers/src/vehicle_providers/base.py            + TripPathProvider
vehicle_providers/src/vehicle_providers/tessie_provider.py + get_path
vehicle_providers/src/vehicle_providers/registry.py        + VehicleProviders.get_path
vehicle_providers/src/vehicle_providers/__init__.py        + exports
vehicle_providers/tests/test_tessie_provider.py, test_providers.py   + tests
README.md                                  + path docs
```

---

### Task 1: `parse_path` and `TessieClient.get_path`

**Files:**
- Create: `tessie/tests/fixtures/path.json`
- Modify: `tessie/src/tessie_read/mapping.py`, `tessie/src/tessie_read/client.py`
- Test: `tessie/tests/test_tessie_mapping.py`, `tessie/tests/test_tessie_client.py`

**Interfaces:**
- Produces:
  - `tessie_read.mapping.parse_path(payload: dict) -> list[dict]` — each `{"latitude": float, "longitude": float}`, input order kept, malformed items skipped
  - `TessieClient.get_path(vin: str, since: datetime, until: datetime, *, simplify: bool = True) -> list[dict]`

- [ ] **Step 1: Write the fixture and failing tests**

`tessie/tests/fixtures/path.json` (fake coordinates):

```json
{
  "results": [
    "50.0000,14.0000",
    "50.0010,14.0010",
    " 50.0020 , 14.0020 ",
    "50.0030,14.0030"
  ]
}
```

Append to `tessie/tests/test_tessie_mapping.py` (add `parse_path` to the existing import from `tessie_read.mapping`):

```python
def test_parse_path_strings_in_order_and_whitespace_tolerant() -> None:
    points = parse_path(_load("path.json"))
    assert points == [
        {"latitude": 50.0, "longitude": 14.0},
        {"latitude": 50.001, "longitude": 14.001},
        {"latitude": 50.002, "longitude": 14.002},
        {"latitude": 50.003, "longitude": 14.003},
    ]


def test_parse_path_detail_objects() -> None:
    payload = {
        "results": [
            {"latitude": 1.5, "longitude": 2.5, "timestamp": 1792000000, "speed": 10},
            {"latitude": "3.5", "longitude": "4.5"},
        ]
    }
    assert parse_path(payload) == [
        {"latitude": 1.5, "longitude": 2.5},
        {"latitude": 3.5, "longitude": 4.5},
    ]


@pytest.mark.parametrize(
    "bad",
    [
        "abc",
        "1,2,3",
        "",
        ",",
        "1,",
        None,
        12,
        [],
        "91,0",
        "-91,0",
        "0,181",
        "0,-181",
        "nan,1",
        "1,inf",
        {"latitude": 1.0},
        {"longitude": 1.0},
        {"latitude": None, "longitude": None},
        {"latitude": "x", "longitude": 1},
    ],
)
def test_parse_path_skips_malformed_items(bad) -> None:
    payload = {"results": ["10,20", bad, "30,40"]}
    assert parse_path(payload) == [
        {"latitude": 10.0, "longitude": 20.0},
        {"latitude": 30.0, "longitude": 40.0},
    ]


def test_parse_path_empty_and_missing() -> None:
    assert parse_path({"results": []}) == []
    assert parse_path({}) == []
    assert parse_path({"results": None}) == []


def test_parse_path_three_thousand_points_fast() -> None:
    rows = [f"{50 + i / 100000:.5f},{14 + i / 100000:.5f}" for i in range(3000)]
    t0 = time.perf_counter()
    points = parse_path({"results": rows})
    assert len(points) == 3000
    assert points[0] == {"latitude": 50.0, "longitude": 14.0}
    assert points[-1]["latitude"] == pytest.approx(50.02999)
    assert time.perf_counter() - t0 < 1.0
```

(`import pytest` and `import time` are already at the top of that file or must be added to its import block, sorted per ruff.)

Append to `tessie/tests/test_tessie_client.py`:

```python
def test_get_path_params_and_parse() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.raw_path.decode().split("?")[0]
        seen["params"] = dict(request.url.params)
        seen["auth"] = request.headers["Authorization"]
        return httpx.Response(200, json=_fix("path.json"))

    since = datetime(2026, 10, 16, 6, 0, tzinfo=UTC)
    until = datetime(2026, 10, 16, 7, 0, tzinfo=UTC)
    points = _client(handler).get_path("VIN1", since, until)
    assert seen["path"] == "/VIN1/path"
    assert seen["params"] == {
        "from": str(int(since.timestamp())),
        "to": str(int(until.timestamp())),
        "simplify": "true",
    }
    assert seen["auth"] == f"Bearer {SECRET}"
    assert len(points) == 4 and points[0] == {"latitude": 50.0, "longitude": 14.0}


def test_get_path_simplify_false_and_vin_is_encoded() -> None:
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["raw"] = request.url.raw_path.decode()
        return httpx.Response(200, json={"results": []})

    t = datetime(2026, 10, 16, tzinfo=UTC)
    assert _client(handler).get_path("a/b?c", t, t, simplify=False) == []
    assert seen["raw"].startswith("/a%2Fb%3Fc/path?")
    assert "simplify=false" in seen["raw"]


def test_get_path_naive_datetimes_rejected() -> None:
    client = _client(lambda r: httpx.Response(200, json={"results": []}))
    aware = datetime(2026, 10, 16, tzinfo=UTC)
    with pytest.raises(ValueError, match="timezone"):
        client.get_path("VIN1", datetime(2026, 10, 16), aware)
    with pytest.raises(ValueError, match="timezone"):
        client.get_path("VIN1", aware, datetime(2026, 10, 17))


def test_get_path_errors_follow_the_contract() -> None:
    t = datetime(2026, 10, 16, tzinfo=UTC)
    with pytest.raises(TessieAuthError):
        _client(lambda r: httpx.Response(401, json={})).get_path("V", t, t)
    with pytest.raises(TessieVehicleInactiveError):
        _client(
            lambda r: httpx.Response(403, json={"error": "Vehicle is not active"})
        ).get_path("V", t, t)
    for body in ([], None, "x", 5):
        with pytest.raises(TessieApiError):
            _client(lambda r, b=body: httpx.Response(200, json=b)).get_path("V", t, t)
    with pytest.raises(TessieApiError):
        _client(lambda r: httpx.Response(200, text="<html>")).get_path("V", t, t)
```

(Reuse the file's existing imports and helpers `_client`, `_fix`, `SECRET`; add `UTC`/`datetime`/`pytest` and the exception classes to the import block if not already imported.)

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tessie/tests -q`
Expected: FAIL — `ImportError: cannot import name 'parse_path'` / `AttributeError: ... get_path`.

- [ ] **Step 3: Implement `parse_path`**

In `tessie/src/tessie_read/mapping.py` add `import math` to the imports and:

```python
def parse_path(payload: dict) -> list[dict]:
    """Normalize GET /{vin}/path: "lat,lon" strings or detail objects -> coordinate dicts."""
    points: list[dict] = []
    for item in payload.get("results") or []:
        coords = _coords(item)
        if coords is not None:
            points.append({"latitude": coords[0], "longitude": coords[1]})
    return points


def _coords(item: Any) -> tuple[float, float] | None:
    if isinstance(item, str):
        parts = item.split(",")
        if len(parts) != 2:
            return None
        lat, lon = _float_or_none(parts[0].strip() or None), _float_or_none(
            parts[1].strip() or None
        )
    elif isinstance(item, dict):
        lat, lon = _float_or_none(item.get("latitude")), _float_or_none(
            item.get("longitude")
        )
    else:
        return None
    if lat is None or lon is None:
        return None
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None
    return lat, lon
```

- [ ] **Step 4: Implement `TessieClient.get_path`**

In `tessie/src/tessie_read/client.py` import `parse_path` next to the other parsers and add after `list_drives`:

```python
    def get_path(
        self,
        vin: str,
        since: datetime,
        until: datetime,
        *,
        simplify: bool = True,
    ) -> list[dict]:
        params = {
            "from": str(_unix_seconds(since)),
            "to": str(_unix_seconds(until)),
            "simplify": "true" if simplify else "false",
        }
        return _parse(parse_path, self._get(f"/{quote(vin, safe='')}/path", params))
```

- [ ] **Step 5: Run tests and lint**

Run: `uv run pytest tessie/tests -q && uv run ruff check tessie && uv run ruff format --check tessie`
Expected: all PASS; if `ruff format --check` flags only the new code, run `uv run ruff format` on the touched files.

- [ ] **Step 6: Commit**

```bash
git add tessie
git commit -m "feat(tessie): add trip path (GPS route) client and mapping

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 2: `PathPoint`, `TripPathProvider`, `TessieProvider.get_path`, `VehicleProviders.get_path`

**Files:**
- Modify: `vehicle_providers/src/vehicle_providers/models.py`, `base.py`, `tessie_provider.py`, `registry.py`, `__init__.py`, `README.md`
- Test: `vehicle_providers/tests/test_tessie_provider.py`, `vehicle_providers/tests/test_providers.py`

**Interfaces:**
- Consumes: `TessieClient.get_path` (Task 1).
- Produces:
  - `models.PathPoint(latitude: float, longitude: float)` frozen, slots, `to_dict()`
  - `base.TripPathProvider` (`@runtime_checkable` Protocol): `get_path(self, vin: str, since: datetime, until: datetime) -> list[PathPoint]`
  - `TessieProvider.get_path(vin, since, until) -> list[PathPoint]`
  - `VehicleProviders.get_path(vin, *provider_names, since, until) -> list[PathPoint]` (first capable provider, else `UnsupportedCapabilityError`)

- [ ] **Step 1: Write the failing tests**

In `vehicle_providers/tests/test_tessie_provider.py` extend the existing `_FakeClient` with:

```python
    def get_path(self, vin, since, until, *, simplify=True):
        self.path_calls.append((vin, since, until, simplify))
        return [{"latitude": 1.0, "longitude": 2.0}, {"latitude": 3.0, "longitude": 4.0}]
```

(add `self.path_calls: list[tuple] = []` in its `__init__`) and append:

```python
def test_get_path_maps_points_and_forwards_window() -> None:
    client = _FakeClient()
    p = TessieProvider(client)  # type: ignore[arg-type]
    since = datetime(2026, 10, 16, 6, 0, tzinfo=UTC)
    until = datetime(2026, 10, 16, 7, 0, tzinfo=UTC)
    points = p.get_path("VIN1", since, until)
    assert points == [PathPoint(1.0, 2.0), PathPoint(3.0, 4.0)]
    assert client.path_calls == [("VIN1", since, until, True)]


def test_tessie_provider_is_trip_path_provider() -> None:
    assert isinstance(TessieProvider(_FakeClient()), TripPathProvider)  # type: ignore[arg-type]
```

(import `PathPoint` from `vehicle_providers.models` and `TripPathProvider` from `vehicle_providers.base`.)

In `vehicle_providers/tests/test_providers.py` (imports at the top of the file, sorted) append:

```python
class _FakeTessiePath(_FakeTesla):
    name = "tessie"

    def get_path(self, vin, since, until):
        return [PathPoint(1.0, 2.0)]


def test_get_path_uses_first_capable_provider() -> None:
    t = datetime(2026, 10, 16, tzinfo=UTC)
    p = VehicleProviders({"tesla": _FakeTesla(), "tessie": _FakeTessiePath()})  # type: ignore[arg-type]
    assert p.get_path("VIN1", since=t, until=t) == [PathPoint(1.0, 2.0)]
    assert p.get_path("VIN1", "tessie", since=t, until=t) == [PathPoint(1.0, 2.0)]


def test_get_path_unsupported_raises_clear_error() -> None:
    t = datetime(2026, 10, 16, tzinfo=UTC)
    p = VehicleProviders({"tesla": _FakeTesla()})  # type: ignore[arg-type]
    with pytest.raises(UnsupportedCapabilityError, match="trip path"):
        p.get_path("VIN1", since=t, until=t)
    with pytest.raises(UnsupportedCapabilityError):
        p.get_path("VIN1", "tesla", since=t, until=t)
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest vehicle_providers/tests -q`
Expected: FAIL (`ImportError: PathPoint` / `TripPathProvider`).

- [ ] **Step 3: Implement**

`models.py` add:

```python
@dataclass(frozen=True, slots=True)
class PathPoint:
    latitude: float
    longitude: float

    def to_dict(self) -> dict:
        return asdict(self)
```

`base.py` import `PathPoint` with the other models and add:

```python
@runtime_checkable
class TripPathProvider(Protocol):
    def get_path(
        self,
        vin: str,
        since: datetime,
        until: datetime,
    ) -> list[PathPoint]: ...
```

`tessie_provider.py` import `PathPoint` and add:

```python
    def get_path(
        self,
        vin: str,
        since: datetime,
        until: datetime,
    ) -> list[PathPoint]:
        return [
            PathPoint(latitude=row["latitude"], longitude=row["longitude"])
            for row in self._client.get_path(vin, since, until)
        ]
```

`registry.py` import `PathPoint`, `TripPathProvider` and add:

```python
    def get_path(
        self,
        vin: str,
        *provider_names: str,
        since: datetime,
        until: datetime,
    ) -> list[PathPoint]:
        """Get the GPS route of a time window via the first provider that supports it."""
        for provider in self._selected(provider_names):
            if isinstance(provider, TripPathProvider):
                return provider.get_path(vin, since, until)
        raise UnsupportedCapabilityError(
            "No selected provider supports trip path "
            f"(loaded: {', '.join(self.names) or '-'})"
        )
```

`__init__.py`: export `PathPoint`. `README.md`: document `get_path` (Tessie only, Tesla raises `UnsupportedCapabilityError`; returns ordered `PathPoint`s; `simplify` is on by default in the client; needs tz-aware `since`/`until`).

- [ ] **Step 4: Run the whole suite and lint**

Run: `uv run pytest -q && uv run ruff check main.py vehicle_providers tessie && uv run ruff format --check main.py vehicle_providers tessie`
Expected: PASS (existing 76 + new tests), ruff clean.

- [ ] **Step 5: Commit**

```bash
git add vehicle_providers README.md
git commit -m "feat(vehicle_providers): add optional trip path capability

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

## Self-review (spec coverage)

- Frontend spec "Map / Library": `get_path` over `GET /{vin}/path`, `PathPoint`, optional `TripPathProvider`: Tasks 1-2.
- Error contract and tz-aware bounds: Task 1 tests. Review-focus items each map to a test in the named task.

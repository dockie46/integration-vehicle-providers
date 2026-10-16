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


def test_non_json_success_body_is_api_error() -> None:
    client = _client(lambda r: httpx.Response(200, text="<html>"))
    with pytest.raises(TessieApiError) as exc:
        client.list_vehicles()
    assert exc.value.status_code == 200
    assert not isinstance(exc.value, TessieAuthError)


def test_transport_failure_is_api_error_without_token() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("t")

    client = _client(handler)
    with pytest.raises(TessieApiError) as exc:
        client.list_vehicles()
    assert type(exc.value) is TessieApiError
    assert exc.value.status_code is None
    assert SECRET not in str(exc.value)


def test_empty_token_rejected() -> None:
    with pytest.raises(TessieAuthError):
        TessieClient("   ")


@pytest.mark.parametrize("raw", [b"[]", b"null", b'"x"', b"5"])
def test_non_dict_top_level_json_raises_api_error(raw: bytes) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=raw)

    c = _client(handler)
    with pytest.raises(TessieApiError):
        c.list_vehicles()
    with pytest.raises(TessieApiError):
        c.get_state("VIN1")
    with pytest.raises(TessieApiError):
        c.list_drives("VIN1")


def test_parse_failure_is_wrapped_without_payload_content() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"drive_state": "leaky-secret-value"})

    with pytest.raises(TessieApiError) as info:
        _client(handler).get_state("VIN1")
    assert "leaky-secret-value" not in str(info.value)


def test_vin_is_percent_encoded_in_path() -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.raw_path.decode())
        return httpx.Response(200, json={"results": []})

    c = _client(handler)
    c.get_state("a/b?c")
    c.list_drives("a/b?c")
    assert paths[0].startswith("/a%2Fb%3Fc/state?")
    assert paths[1].startswith("/a%2Fb%3Fc/drives?")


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

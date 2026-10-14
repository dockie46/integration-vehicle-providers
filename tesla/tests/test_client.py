"""Unit tests for TeslaClient with httpx MockTransport."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from tesla_read.auth import TeslaCredentials
from tesla_read.client import TeslaApiError, TeslaClient

FIX = Path(__file__).parent / "fixtures"


def _creds(**kwargs: object) -> TeslaCredentials:
    base: dict = dict(
        client_id="cid",
        client_secret="sec",
        refresh_token="rt",
        audience="https://fleet-api.prd.eu.vn.cloud.tesla.com",
        token_url="https://fleet-auth.prd.vn.cloud.tesla.com/oauth2/v3/token",
        access_token="old",
        expires_at=0.0,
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


def test_get_vehicle_data_wakes_on_408(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tesla_read.client.time.sleep", lambda _s: None)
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
    parsed = client.get_vehicle_data(vin)
    assert abs(parsed["odometer_km"] - 1609.344) < 0.01
    assert state["n"] == 2


def test_ensures_refresh_when_expires_at_is_none() -> None:
    list_payload = json.loads((FIX / "vehicles_list.json").read_text())
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(f"{request.method} {request.url.path}")
        if request.url.path.endswith("/token"):
            return httpx.Response(
                200,
                json={
                    "access_token": "fresh",
                    "expires_in": 3600,
                    "refresh_token": "rt2",
                },
            )
        if request.url.path.endswith("/vehicles"):
            assert request.headers["Authorization"] == "Bearer fresh"
            return httpx.Response(200, json=list_payload)
        return httpx.Response(404)

    client = TeslaClient(
        _creds(access_token="stale", expires_at=None),
        transport=httpx.MockTransport(handler),
    )
    client.list_vehicles()
    assert any("/token" in c for c in calls)
    assert client.refresh_token == "rt2"


def test_get_vehicle_data_raises_after_wake_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tesla_read.client.time.sleep", lambda _s: None)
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

"""Unit tests for TessieProvider adapter."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from tessie_read.client import TessieAuthError

from vehicle_providers.base import DriveHistoryProvider, TripPathProvider
from vehicle_providers.models import DriveItem, PathPoint
from vehicle_providers.tessie_provider import TessieProvider


class _FakeClient:
    def __init__(self) -> None:
        self.drive_calls: list[tuple] = []
        self.path_calls: list[tuple] = []
        self.closed = 0

    def close(self):
        self.closed += 1

    def get_path(self, vin, since, until, *, simplify=True):
        self.path_calls.append((vin, since, until, simplify))
        return [
            {"latitude": 1.0, "longitude": 2.0},
            {"latitude": 3.0, "longitude": 4.0},
        ]

    def list_vehicles(self, limit=None):
        return [
            {
                "id": "2001",
                "vin": "VIN1",
                "display_name": "Red",
                "state": "online",
                "active": True,
            },
            {
                "id": "2002",
                "vin": "VIN2",
                "display_name": "",
                "state": "online",
                "active": False,
            },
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


@pytest.mark.parametrize("content", ["[]", '{"api_token": 5}'])
def test_available_false_for_non_dict_or_bad_token_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str
) -> None:
    monkeypatch.delenv("TESSIE_API_TOKEN", raising=False)
    creds = tmp_path / "credentials"
    creds.mkdir()
    (creds / "tessie.json").write_text(content)
    assert TessieProvider.available(tmp_path) is False


def test_close_and_context_manager_delegate_to_client() -> None:
    client = _FakeClient()
    p = TessieProvider(client)  # type: ignore[arg-type]
    p.close()
    assert client.closed == 1
    with TessieProvider(client) as q:  # type: ignore[arg-type]
        assert q.name == "tessie"
    assert client.closed == 2


def test_fixture_through_client_to_drive_items() -> None:
    import json

    import httpx
    from tessie_read import TessieClient

    fixture = json.loads(
        (
            Path(__file__).resolve().parents[2]
            / "tessie"
            / "tests"
            / "fixtures"
            / "drives.json"
        ).read_text()
    )
    client = TessieClient(
        "tok",
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=fixture)),
    )
    drives = TessieProvider(client).list_drives("VIN1")
    assert drives
    assert all(isinstance(d, DriveItem) and d.vin == "VIN1" for d in drives)
    assert all(d.provider == "tessie" and d.external_id for d in drives)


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

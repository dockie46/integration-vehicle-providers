"""Unit tests for TeslaProvider adapter."""

from __future__ import annotations

from pathlib import Path

import pytest

from vehicle_providers.tesla_provider import TeslaProvider


def test_tesla_provider_maps_list() -> None:
    class _C:
        def list_vehicles(self, limit=None):
            return [
                {
                    "id": "1",
                    "vin": "VIN1",
                    "display_name": "Red",
                    "state": "online",
                }
            ]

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


def test_available_false_without_creds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TESLA_CLIENT_ID", raising=False)
    monkeypatch.delenv("TESLA_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("TESLA_REFRESH_TOKEN", raising=False)
    assert TeslaProvider.available(tmp_path) is False


def test_available_false_for_incomplete_credentials_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TESLA_CLIENT_ID", raising=False)
    monkeypatch.delenv("TESLA_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("TESLA_REFRESH_TOKEN", raising=False)
    creds = tmp_path / "credentials"
    creds.mkdir()
    (creds / "tesla.json").write_text('{"client_id": "only"}')
    assert TeslaProvider.available(tmp_path) is False


def test_discover_skips_incomplete_credentials_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from vehicle_providers import VehicleProviders

    monkeypatch.delenv("TESLA_CLIENT_ID", raising=False)
    monkeypatch.delenv("TESLA_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("TESLA_REFRESH_TOKEN", raising=False)
    creds = tmp_path / "credentials"
    creds.mkdir()
    (creds / "tesla.json").write_text('{"client_id": "only"}')
    providers = VehicleProviders.discover(root=tmp_path)
    assert providers.names == []

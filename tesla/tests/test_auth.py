"""Unit tests for Tesla credentials loader."""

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

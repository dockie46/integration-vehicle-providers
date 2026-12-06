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


@pytest.mark.parametrize("content", ["[]", '{"api_token": 5}', "{not json"])
def test_malformed_file_raises_auth_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str
) -> None:
    monkeypatch.delenv("TESSIE_API_TOKEN", raising=False)
    path = tmp_path / "tessie.json"
    path.write_text(content)
    with pytest.raises(TessieAuthError):
        load_api_token(path)


@pytest.mark.parametrize("content", ["[]", '{"api_token": 5}', "{not json", "{}"])
def test_unusable_file_falls_back_to_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str
) -> None:
    monkeypatch.setenv("TESSIE_API_TOKEN", "envtok")
    path = tmp_path / "tessie.json"
    path.write_text(content)
    assert load_api_token(path) == "envtok"

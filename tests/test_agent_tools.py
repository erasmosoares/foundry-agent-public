"""Tests for configuring the Foundry File Search tool."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.app.tools import load_vector_store_id


def test_load_vector_store_id_prefers_environment(monkeypatch, tmp_path):
    manifest_path = tmp_path / "vector-store.json"
    manifest_path.write_text('{"vector_store_id":"vs_manifest"}', encoding="utf-8")
    monkeypatch.setenv("FILE_SEARCH_VECTOR_STORE_ID", "vs_environment")

    assert load_vector_store_id(manifest_path) == "vs_environment"


def test_load_vector_store_id_falls_back_to_manifest(monkeypatch, tmp_path):
    manifest_path = tmp_path / "vector-store.json"
    manifest_path.write_text('{"vector_store_id":"vs_manifest"}', encoding="utf-8")
    monkeypatch.delenv("FILE_SEARCH_VECTOR_STORE_ID", raising=False)

    assert load_vector_store_id(manifest_path) == "vs_manifest"

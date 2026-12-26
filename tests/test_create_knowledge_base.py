"""Tests for Foundry vector-store indexing status handling."""

from __future__ import annotations

from enum import Enum
from types import SimpleNamespace

import pytest

from src.knowledge.ingestion import wait_for_store_ready


class StoreStatus(Enum):
    COMPLETED = "completed"
    FAILED = "failed"


class FakeClient:
    def __init__(self, status: StoreStatus):
        self.vector_stores = SimpleNamespace(
            retrieve=lambda vector_store_id: SimpleNamespace(status=status)
        )


def test_wait_for_store_ready_accepts_completed_enum(monkeypatch, capsys):
    monkeypatch.setattr("src.knowledge.ingestion.time.sleep", lambda _: None)

    wait_for_store_ready(FakeClient(StoreStatus.COMPLETED), "vs_test")

    assert "Vector store vs_test is ready." in capsys.readouterr().out


def test_wait_for_store_ready_raises_for_failed_enum(monkeypatch):
    monkeypatch.setattr("src.knowledge.ingestion.time.sleep", lambda _: None)

    with pytest.raises(RuntimeError, match="status 'failed'"):
        wait_for_store_ready(FakeClient(StoreStatus.FAILED), "vs_test")

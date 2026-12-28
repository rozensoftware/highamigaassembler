"""Shared pytest fixtures for RozGEfAC IDE tests."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def isolate_rozgefac_qsettings(monkeypatch: pytest.MonkeyPatch):
    """Keep IDE tests from writing the user's RozGEfAC QSettings conf."""
    try:
        from rozgefac.services import ide_settings as ide
    except ImportError:
        yield
        return
    monkeypatch.setattr(ide, "ORG", "RozensoftwareTest")
    monkeypatch.setattr(ide, "APP", "RozGEfACPytest")
    yield

"""Fixtures for the Home Assistant tests."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _macos_dbus(monkeypatch: pytest.MonkeyPatch) -> None:
    """The Bluetooth mocks pretend to be Linux; on macOS dbus-fast has no unpack_variants, so pass data through."""
    import bluetooth_adapters.dbus as adapters_dbus

    if adapters_dbus.unpack_variants is None:
        monkeypatch.setattr(adapters_dbus, "unpack_variants", lambda value: value)


@pytest.fixture(autouse=True)
def _no_deprecated_calls(caplog: pytest.LogCaptureFixture):
    """Home Assistant only logs a custom integration's use of a deprecated API; make that a test failure."""
    yield
    reports = [
        r.getMessage()
        for r in caplog.get_records("call")
        if r.name == "homeassistant.helpers.frame" and "custom integration 'nowmean'" in r.getMessage()
    ]
    assert not reports, reports


@pytest.fixture(autouse=True)
def _setup(_macos_dbus: None, enable_custom_integrations: None, mock_bluetooth: None) -> None:
    """Load custom integrations from the repository and keep Bluetooth from touching real adapters."""

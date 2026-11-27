"""Diagnostics: what the frame advertises (no picture data)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant

from . import NowMeanConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: NowMeanConfigEntry) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data.coordinator
    info = coordinator.info
    return {
        "advertisement": asdict(info) if info else None,
        "model": info.model if info else None,
        "unsupported": info.unsupported() if info else None,
        "rssi": coordinator.rssi,
        "available": coordinator.available,
        "draw_wait_s": round(entry.runtime_data.gate.wait_time(), 1),
    }

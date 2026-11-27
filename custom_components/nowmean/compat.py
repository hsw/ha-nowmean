"""What differs between the Home Assistant versions this integration supports (2025.7 and later).

Home Assistant 2026.9 moved from voluptuous to probatio, and later releases added helpers that 2025.7 lacks;
everything version-dependent is resolved here, once.
"""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING, Any

from homeassistant.components.http.auth import async_sign_path
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr

try:  # Home Assistant 2026.9+
    import probatio as vol
except ImportError:  # pragma: no cover - older Home Assistant
    import voluptuous as vol  # type: ignore[no-redef]

try:  # newer Home Assistant: a source's own image (cameras, image entities) without resolving a URL
    from homeassistant.components.media_source import async_get_media_image
except ImportError:  # pragma: no cover
    async_get_media_image = None

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

from .const import DOMAIN

__all__ = ["async_get_media_image", "vol"]


def reachability_reason(hass: HomeAssistant, address: str) -> str:
    """Why the address cannot be connected to, as Home Assistant explains it, if it can."""
    try:
        from homeassistant.components.bluetooth import (
            BluetoothReachabilityIntent,
            async_address_reachability_diagnostics,
        )
    except ImportError:
        return "it has not been heard by a connectable Bluetooth adapter or proxy recently"
    return async_address_reachability_diagnostics(hass, address.upper(), BluetoothReachabilityIntent.CONNECTION)


def sign_path(hass: HomeAssistant, path: str) -> str:
    """A signed URL path for fetching media from this Home Assistant."""
    return async_sign_path(hass, path, timedelta(minutes=5), use_content_user=True)


def entry_for_device(hass: HomeAssistant, device_id: str) -> ConfigEntry[Any]:
    """The loaded config entry of this integration that owns the device."""
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="invalid_device", translation_placeholders={"device": device_id}
        )
    # Home Assistant 2026.11 gives a device one config entry (config_entry_id) and deprecates config_entries
    entry_ids = [device.config_entry_id] if hasattr(device, "config_entry_id") else device.config_entries
    for entry_id in entry_ids:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is not None and entry.domain == DOMAIN:
            if entry.state is not ConfigEntryState.LOADED:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="not_loaded",
                    translation_placeholders={"name": entry.title},
                )
            return entry
    raise ServiceValidationError(
        translation_domain=DOMAIN, translation_key="invalid_device", translation_placeholders={"device": device_id}
    )

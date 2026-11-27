"""NowMean e-paper frames over Bluetooth LE."""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass, field

from homeassistant.components.bluetooth import (
    BluetoothReachabilityIntent,
    async_address_reachability_diagnostics,
    async_last_service_info,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, MANUFACTURER
from .coordinator import NowMeanCoordinator
from .nowmean_ble import COMPANY_ID, DrawGate, FrameInfo, parse
from .services import async_setup_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS: list[Platform] = [Platform.SENSOR]


@dataclass
class NowMeanRuntimeData:
    """Runtime data of one frame."""

    coordinator: NowMeanCoordinator
    gate: DrawGate = field(default_factory=DrawGate)
    upload_task: asyncio.Task | None = None


type NowMeanConfigEntry = ConfigEntry[NowMeanRuntimeData]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the integration: its actions."""
    async_setup_services(hass)
    return True


def _update_device(hass: HomeAssistant, entry: NowMeanConfigEntry, name: str, info: FrameInfo | None) -> None:
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        connections={(CONNECTION_BLUETOOTH, entry.unique_id)},
        manufacturer=MANUFACTURER,
        name=name,
        model=info.model if info else None,
        sw_version=str(info.firmware) if info and info.firmware is not None else None,
    )


async def async_setup_entry(hass: HomeAssistant, entry: NowMeanConfigEntry) -> None:
    """Set up a frame from a config entry."""
    address = entry.unique_id
    assert address is not None
    service_info = async_last_service_info(hass, address, connectable=True)
    if service_info is None:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="device_not_found",
            translation_placeholders={
                "address": address,
                "reason": async_address_reachability_diagnostics(
                    hass, address.upper(), BluetoothReachabilityIntent.CONNECTION
                ),
            },
        )
    data = service_info.manufacturer_data.get(COMPANY_ID)
    info = parse(data) if data is not None else None
    _update_device(hass, entry, service_info.name or entry.title, info)

    coordinator = NowMeanCoordinator(hass, address)
    coordinator.info = info
    coordinator.frame_name = service_info.name
    entry.runtime_data = NowMeanRuntimeData(coordinator=coordinator)

    seen = {"model": info.model if info else None, "fw": info.firmware if info else None}

    @callback
    def _on_advert() -> None:
        new = coordinator.info
        if new is not None and (new.model != seen["model"] or new.firmware != seen["fw"]):
            seen.update(model=new.model, fw=new.firmware)
            _update_device(hass, entry, coordinator.frame_name or entry.title, new)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(coordinator.async_add_listener(_on_advert))
    entry.async_on_unload(coordinator.async_start())


async def async_unload_entry(hass: HomeAssistant, entry: NowMeanConfigEntry) -> None:
    """Unload a config entry."""
    if (task := entry.runtime_data.upload_task) and not task.done():
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)

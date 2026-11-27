"""NowMean e-paper frames over Bluetooth LE."""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass, field
import logging

from homeassistant.components.bluetooth import async_last_service_info
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.typing import ConfigType

from .compat import reachability_reason
from .const import DAILY_SYNC_AT, DOMAIN, MANUFACTURER
from .coordinator import NowMeanCoordinator
from .frame_io import async_sync_clock, task_name
from .nowmean_ble import COMPANY_ID, DrawGate, FrameInfo, parse
from .services import async_setup_services

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.SENSOR, Platform.TEXT]


@dataclass
class NowMeanRuntimeData:
    """Runtime data of one frame."""

    coordinator: NowMeanCoordinator
    gate: DrawGate = field(default_factory=DrawGate)
    task: asyncio.Task | None = None  # what is talking to the frame now
    memo: str = ""  # the memo strip's text, kept by the memo entity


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


async def async_setup_entry(hass: HomeAssistant, entry: NowMeanConfigEntry) -> bool:
    """Set up a frame from a config entry."""
    address = entry.unique_id
    assert address is not None
    service_info = async_last_service_info(hass, address, connectable=True)
    if service_info is None:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="device_not_found",
            translation_placeholders={"address": address, "reason": reachability_reason(hass, address)},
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

    if not entry.pref_disable_polling:  # the integration's standard "poll for changes" switch turns this off
        hour, minute = DAILY_SYNC_AT

        @callback
        def _daily(_now) -> None:
            entry.async_create_background_task(hass, _async_daily_sync(hass, entry), task_name(entry, "daily clock"))

        entry.async_on_unload(async_track_time_change(hass, _daily, hour=hour, minute=minute, second=0))
    return True  # older Home Assistant needs True; newer ignores a boolean from a custom integration


async def async_unload_entry(hass: HomeAssistant, entry: NowMeanConfigEntry) -> bool:
    """Unload a config entry."""
    if (task := entry.runtime_data.task) and not task.done():
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_daily_sync(hass: HomeAssistant, entry: NowMeanConfigEntry) -> None:
    """Keep the frame's clock right, through daylight saving changes too; a miss is retried the next day."""
    try:
        await async_sync_clock(hass, entry)
    except HomeAssistantError as err:
        _LOGGER.warning("%s: daily clock sync failed: %s", entry.title, err)

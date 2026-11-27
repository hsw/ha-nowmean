"""Setting up a frame: device, sensors, unload."""

from __future__ import annotations

from custom_components.nowmean.const import DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from .helpers import ADDRESS, NAME, MockConfigEntry, inject, service_info, the_device


async def _setup(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=ADDRESS, title=NAME)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id) or entry.state is ConfigEntryState.SETUP_RETRY
    await hass.async_block_till_done()
    return entry


async def test_not_ready_until_heard(hass: HomeAssistant) -> None:
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_creates_the_device_and_sensors(hass: HomeAssistant) -> None:
    await _setup_bluetooth_and_inject(hass)
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED

    device = the_device(hass, entry)
    assert device.manufacturer == "NowMean"
    assert device.model == "1024×600 E6"
    assert device.sw_version == "21"

    inject(hass, service_info(bytes.fromhex("43134915")))  # battery 73 %
    await hass.async_block_till_done()
    assert hass.states.get("sensor.nm000001_battery").state == "73"

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_firmware_change_updates_the_device(hass: HomeAssistant) -> None:
    await _setup_bluetooth_and_inject(hass)
    entry = await _setup(hass)
    inject(hass, service_info(bytes.fromhex("43136416")))  # firmware 22
    await hass.async_block_till_done()
    assert the_device(hass, entry).sw_version == "22"


async def _setup_bluetooth_and_inject(hass: HomeAssistant) -> None:
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, "bluetooth", {})
    await hass.async_block_till_done()
    inject(hass, service_info())
    await hass.async_block_till_done()

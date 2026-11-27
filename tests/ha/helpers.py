"""Shared helpers; only public Home Assistant APIs, so they run on every supported release."""

from __future__ import annotations

import time

from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData

from homeassistant.components.bluetooth import BluetoothServiceInfoBleak, async_get_advertisement_callback
from homeassistant.components.bluetooth.const import SOURCE_LOCAL
from homeassistant.core import HomeAssistant

try:  # Home Assistant 2026.11+: the test package published by Home Assistant
    from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
except ImportError:  # older releases: the community package that tracked them
    from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

ADDRESS = "AA:BB:CC:DD:EE:01"
NAME = "NM000001"
E6_1024 = bytes.fromhex("43136415")  # E6, panel TA, 1024×600, 0°, battery 100 %, firmware 21
BWR_800 = bytes.fromhex("13085015")  # BWR, panel TA, 800×480, battery 80 %
FFBB = "0000ffbb-0000-1000-8000-00805f9b34fb"

__all__ = ["ADDRESS", "E6_1024", "NAME", "MockConfigEntry", "async_fire_time_changed", "inject", "service_info"]


def _ble_device(address: str, name: str, rssi: int) -> BLEDevice:
    try:
        return BLEDevice(address, name, {})
    except TypeError:  # bleak before 1.0 also took the RSSI
        return BLEDevice(address, name, {}, rssi)  # type: ignore[call-arg]


def service_info(
    data: bytes | None = E6_1024, *, address: str = ADDRESS, name: str = NAME, rssi: int = -60
) -> BluetoothServiceInfoBleak:
    """A NowMean advertisement."""
    manufacturer_data = {0xABC8: data} if data is not None else {}
    adv = AdvertisementData(
        local_name=name,
        manufacturer_data=manufacturer_data,
        service_data={},
        service_uuids=[FFBB],
        tx_power=None,
        rssi=rssi,
        platform_data=(),
    )
    return BluetoothServiceInfoBleak(
        name=name,
        address=address,
        rssi=rssi,
        manufacturer_data=manufacturer_data,
        service_data={},
        service_uuids=[FFBB],
        source=SOURCE_LOCAL,
        device=_ble_device(address, name, rssi),
        advertisement=adv,
        connectable=True,
        time=time.monotonic(),
        tx_power=None,
    )


def inject(hass: HomeAssistant, info: BluetoothServiceInfoBleak) -> None:
    """Feed an advertisement to Home Assistant's Bluetooth manager."""
    async_get_advertisement_callback(hass)(info)


def the_device(hass: HomeAssistant, entry: MockConfigEntry):
    """The one device of a config entry (looked up the same way on every supported release)."""
    from homeassistant.helpers import device_registry as dr

    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return device

"""Passive BLE coordinator: keeps the frame's latest advertisement."""

from __future__ import annotations

import logging
from typing import override

from homeassistant.components.bluetooth import (
    BluetoothChange,
    BluetoothScanningMode,
    BluetoothServiceInfoBleak,
)
from homeassistant.components.bluetooth.passive_update_coordinator import (
    PassiveBluetoothDataUpdateCoordinator,
)
from homeassistant.core import HomeAssistant, callback

from .nowmean_ble import COMPANY_ID, FrameInfo, parse

_LOGGER = logging.getLogger(__package__)


class NowMeanCoordinator(PassiveBluetoothDataUpdateCoordinator):
    """Tracks one frame by its address and parses each advertisement."""

    def __init__(self, hass: HomeAssistant, address: str) -> None:
        """Initialize the coordinator."""
        super().__init__(hass, _LOGGER, address, BluetoothScanningMode.PASSIVE, connectable=True)
        self.info: FrameInfo | None = None
        self.rssi: int | None = None
        self.frame_name: str | None = None  # the advertised name (the base class has a read-only name)

    @callback
    @override
    def _async_handle_bluetooth_event(self, service_info: BluetoothServiceInfoBleak, change: BluetoothChange) -> None:
        """Handle an advertisement."""
        self.rssi = service_info.rssi
        if service_info.name:
            self.frame_name = service_info.name
        data = service_info.manufacturer_data.get(COMPANY_ID)
        if data is not None and (info := parse(data)) is not None:
            if self.info is not None and info.model != self.info.model:
                _LOGGER.info("%s now advertises %s (was %s)", self.address, info.model, self.info.model)
            self.info = info
        super()._async_handle_bluetooth_event(service_info, change)

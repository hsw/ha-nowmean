"""Config flow: a frame is added from its advertisement alone, without connecting."""

from __future__ import annotations

from typing import Any, override

import probatio

from homeassistant.components.bluetooth import BluetoothServiceInfoBleak, async_discovered_service_info
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_ADDRESS

from .const import DOMAIN, NAME_PREFIX
from .nowmean_ble import COMPANY_ID, FrameInfo, parse


def _frame_info(discovery_info: BluetoothServiceInfoBleak) -> FrameInfo | None:
    """The advertised frame, or None if this is not a NowMean frame."""
    if not (discovery_info.name or "").startswith(NAME_PREFIX):
        return None
    data = discovery_info.manufacturer_data.get(COMPANY_ID)
    return parse(data) if data is not None else None


class NowMeanConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for NowMean frames."""

    def __init__(self) -> None:
        """Initialize the flow."""
        self._discovery_info: BluetoothServiceInfoBleak | None = None
        self._discovered: dict[str, BluetoothServiceInfoBleak] = {}

    @override
    async def async_step_bluetooth(self, discovery_info: BluetoothServiceInfoBleak) -> ConfigFlowResult:
        """Handle a frame found by Bluetooth discovery."""
        info = _frame_info(discovery_info)
        if info is None:
            return self.async_abort(reason="not_supported")
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        if (reason := info.unsupported()) is not None:
            return self.async_abort(reason=reason.value, description_placeholders={"model": info.model})
        self._discovery_info = discovery_info
        self.context["title_placeholders"] = {"name": discovery_info.name, "model": info.model}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Confirm a discovered frame."""
        assert self._discovery_info is not None
        if user_input is not None:
            return self.async_create_entry(title=self._discovery_info.name, data={})
        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm", description_placeholders=self.context["title_placeholders"]
        )

    @override
    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Pick one of the frames in range."""
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=self._discovered[address].name, data={})

        current = self._async_current_ids(include_ignore=False)
        for discovery_info in async_discovered_service_info(self.hass, connectable=True):
            address = discovery_info.address
            if address in current or address in self._discovered:
                continue
            info = _frame_info(discovery_info)
            if info is not None and info.unsupported() is None:
                self._discovered[address] = discovery_info
        if not self._discovered:
            return self.async_abort(reason="no_devices_found")
        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_ADDRESS): probatio.In(
                        {addr: f"{info.name} ({addr})" for addr, info in self._discovered.items()}
                    )
                }
            ),
        )

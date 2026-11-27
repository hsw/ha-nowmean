"""Talking to a frame: one link at a time, spaced so the frame can finish drawing, with Home Assistant's connector."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
import logging
from typing import TYPE_CHECKING

from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from homeassistant.components.bluetooth import async_ble_device_from_address
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .compat import reachability_reason
from .const import DOMAIN
from .nowmean_ble import UploadError, pack_memo, render_memo, set_clock

if TYPE_CHECKING:
    from bleak import BleakClient

    from . import NowMeanConfigEntry

_LOGGER = logging.getLogger(__name__)

CONNECT_ATTEMPTS = 3

type Connect = Callable[[], AbstractAsyncContextManager[BleakClient]]


async def async_on_frame[T](
    hass: HomeAssistant, entry: NowMeanConfigEntry, work: Callable[[Connect], Awaitable[T]]
) -> T:
    """Run `work(connect)` once the frame is free; anything that reaches the frame goes through here.

    The frame keeps one link and is busy drawing for about half a minute after each link drops, so work for one
    frame runs one at a time and starts no earlier than the draw gate allows.
    """
    runtime = entry.runtime_data
    address = entry.unique_id
    assert address is not None
    gate = runtime.gate
    async with gate.lock:
        if (wait := gate.wait_time()) > 0:
            _LOGGER.debug("%s: waiting %.1f s for the frame to finish drawing", address, wait)
            await asyncio.sleep(wait)
        if async_ble_device_from_address(hass, address, connectable=True) is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="device_not_found",
                translation_placeholders={"address": address, "reason": reachability_reason(hass, address)},
            )

        @asynccontextmanager
        async def connect():
            device = async_ble_device_from_address(hass, address, connectable=True)
            if device is None:
                raise UploadError("the frame is out of reach")
            client = await establish_connection(
                BleakClientWithServiceCache,
                device,
                runtime.coordinator.frame_name or address,
                max_attempts=CONNECT_ATTEMPTS,
                ble_device_callback=lambda: async_ble_device_from_address(hass, address, connectable=True) or device,
            )
            try:
                yield client
            finally:
                await client.disconnect()

        runtime.task = asyncio.current_task()
        try:
            return await work(connect)
        finally:
            gate.handed_over()
            runtime.task = None


async def async_sync_clock(hass: HomeAssistant, entry: NowMeanConfigEntry) -> int:
    """Set the frame's clock to Home Assistant's local time, with the current memo; returns the attempt count."""
    memo_text = entry.runtime_data.memo
    memo = await hass.async_add_executor_job(_memo_bitmap, memo_text) if memo_text else None

    async def work(connect: Connect) -> int:
        return await set_clock(connect, dt_util.now, memo=memo)

    try:
        attempts = await async_on_frame(hass, entry, work)
    except UploadError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="clock_error", translation_placeholders={"error": str(err)}
        ) from err
    _LOGGER.debug("%s: clock set (attempt %d), memo %r", entry.unique_id, attempts, memo_text)
    return attempts


def _memo_bitmap(text: str) -> bytes:
    return pack_memo(render_memo(text))


def task_name(entry: NowMeanConfigEntry, what: str) -> str:
    """A name for a background task of this frame."""
    return f"{DOMAIN} {entry.title} {what}"

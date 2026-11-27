"""The clock button, the memo entity and the daily clock sync."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from custom_components.nowmean.const import DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from .helpers import ADDRESS, NAME, MockConfigEntry, async_fire_time_changed, inject, service_info

SET_CLOCK = "custom_components.nowmean.frame_io.set_clock"
BUTTON = "button.nm000001_sync_clock"
MEMO = "text.nm000001_memo"


async def _setup(hass: HomeAssistant, **entry_kwargs) -> MockConfigEntry:
    assert await async_setup_component(hass, "bluetooth", {})
    await hass.async_block_till_done()
    inject(hass, service_info())
    await hass.async_block_till_done()
    entry = MockConfigEntry(domain=DOMAIN, unique_id=ADDRESS, title=NAME, **entry_kwargs)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_button_sets_the_clock_without_a_memo(hass: HomeAssistant) -> None:
    await _setup(hass)
    with patch(SET_CLOCK, AsyncMock(return_value=1)) as set_clock:
        await hass.services.async_call("button", "press", {"entity_id": BUTTON}, blocking=True)
    assert set_clock.await_args.kwargs["memo"] is None
    now = set_clock.await_args.args[1]()
    assert now.tzinfo is not None and abs(now - dt_util.now()) < timedelta(seconds=5)


async def test_memo_is_sent_with_the_clock_and_kept(hass: HomeAssistant) -> None:
    await _setup(hass)
    with patch(SET_CLOCK, AsyncMock(return_value=1)) as set_clock:
        await hass.services.async_call("text", "set_value", {"entity_id": MEMO, "value": "Привет"}, blocking=True)
        assert len(set_clock.await_args.kwargs["memo"]) == 1480
        assert hass.states.get(MEMO).state == "Привет"

        # the gate spaces the next talk to the frame; skip the wait
        with patch("custom_components.nowmean.frame_io.asyncio.sleep", AsyncMock()):
            await hass.services.async_call("button", "press", {"entity_id": BUTTON}, blocking=True)
        assert len(set_clock.await_args.kwargs["memo"]) == 1480  # the button keeps the memo


async def test_failed_memo_is_not_kept(hass: HomeAssistant) -> None:
    await _setup(hass)
    from custom_components.nowmean.nowmean_ble import UploadError

    with (
        patch(SET_CLOCK, AsyncMock(side_effect=UploadError("link lost"))),
        pytest.raises(HomeAssistantError) as err,
    ):
        await hass.services.async_call("text", "set_value", {"entity_id": MEMO, "value": "x"}, blocking=True)
    assert err.value.translation_key == "clock_error"
    assert hass.states.get(MEMO).state == ""


async def test_daily_sync(hass: HomeAssistant) -> None:
    await _setup(hass)
    # jumping to 03:05 ages the frame's advertisement out of Bluetooth's history; keep it reachable
    with (
        patch(SET_CLOCK, AsyncMock(return_value=1)) as set_clock,
        patch("custom_components.nowmean.frame_io.async_ble_device_from_address", return_value=object()),
    ):
        async_fire_time_changed(hass, dt_util.as_utc(_next(3, 5)))
        await hass.async_block_till_done()
    assert set_clock.await_count == 1


async def test_daily_sync_follows_the_polling_switch(hass: HomeAssistant) -> None:
    await _setup(hass, pref_disable_polling=True)
    with patch(SET_CLOCK, AsyncMock(return_value=1)) as set_clock:
        async_fire_time_changed(hass, dt_util.as_utc(_next(3, 5)))
        await hass.async_block_till_done()
    set_clock.assert_not_awaited()


def _next(hour: int, minute: int) -> datetime:
    now = dt_util.now()
    at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return at if at > now else at + timedelta(days=1)

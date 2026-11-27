"""The nowmean.upload_image action."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from PIL import Image
import pytest

from custom_components.nowmean.const import DOMAIN
from custom_components.nowmean.nowmean_ble import UploadError, UploadResult
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.setup import async_setup_component

from .helpers import ADDRESS, BWR_800, NAME, MockConfigEntry, inject, service_info, the_device

IMAGE = {"media_content_id": "media-source://media_source/local/a.png", "media_content_type": "image/png"}
RESULT = UploadResult(attempts=1, mtu=512, frames=611, seconds=12.34)


@pytest.fixture
async def device_id(hass: HomeAssistant) -> str:
    assert await async_setup_component(hass, "bluetooth", {})
    await hass.async_block_till_done()
    inject(hass, service_info())
    await hass.async_block_till_done()
    entry = MockConfigEntry(domain=DOMAIN, unique_id=ADDRESS, title=NAME)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return the_device(hass, entry).id


@pytest.fixture
def picture():
    with patch(
        "custom_components.nowmean.services._async_load_image",
        AsyncMock(return_value=Image.new("RGB", (400, 300), (200, 30, 30))),
    ) as load:
        yield load


async def _call(hass: HomeAssistant, **data):
    return await hass.services.async_call(DOMAIN, "upload_image", data, blocking=True, return_response=True)


async def test_upload_renders_for_the_panel_and_sends(hass: HomeAssistant, device_id: str, picture) -> None:
    with patch("custom_components.nowmean.services.upload", AsyncMock(return_value=RESULT)) as up:
        response = await _call(hass, device_id=device_id, image=IMAGE, fit_mode="cover")
    payload = up.await_args.args[1]
    assert len(payload) == 307_200
    assert set(payload) == {0x33}  # a red picture covering the panel: red (code 3) everywhere
    assert response == {"attempts": 1, "seconds": 12.3, "mtu": 512, "bytes": 307_200}


async def test_second_upload_waits_for_the_frame_to_draw(hass: HomeAssistant, device_id: str, picture) -> None:
    sleep = AsyncMock()
    with (
        patch("custom_components.nowmean.services.upload", AsyncMock(return_value=RESULT)),
        patch("custom_components.nowmean.frame_io.asyncio.sleep", sleep),
    ):
        await _call(hass, device_id=device_id, image=IMAGE)
        sleep.assert_not_awaited()
        await _call(hass, device_id=device_id, image=IMAGE)
    (wait,) = sleep.await_args.args
    assert 30 < wait <= 35


async def test_failed_upload_raises(hass: HomeAssistant, device_id: str, picture) -> None:
    with (
        patch("custom_components.nowmean.services.upload", AsyncMock(side_effect=UploadError("link lost"))),
        pytest.raises(HomeAssistantError) as err,
    ):
        await _call(hass, device_id=device_id, image=IMAGE)
    assert err.value.translation_key == "upload_error"


async def test_frame_that_changed_to_an_unsupported_type_is_refused(
    hass: HomeAssistant, device_id: str, picture
) -> None:
    inject(hass, service_info(BWR_800))
    await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, device_id=device_id, image=IMAGE)
    assert err.value.translation_key == "unsupported_colour"


async def test_unknown_device_is_refused(hass: HomeAssistant, device_id: str, picture) -> None:
    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, device_id="nope", image=IMAGE)
    assert err.value.translation_key == "invalid_device"


async def test_invalid_options_are_refused(hass: HomeAssistant, device_id: str, picture) -> None:
    with pytest.raises(Exception, match=r"rotation"):
        await _call(hass, device_id=device_id, image=IMAGE, rotation=45)

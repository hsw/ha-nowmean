"""The nowmean.upload_image action."""

from __future__ import annotations

import io
import logging
from typing import TYPE_CHECKING, Any

import aiohttp
from PIL import Image, ImageOps

from homeassistant.components.media_source import async_resolve_media
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.network import get_url
from homeassistant.helpers.selector import MediaSelector, MediaSelectorConfig

from .compat import async_get_media_image, entry_for_device, sign_path, vol
from .const import DOMAIN
from .frame_io import Connect, async_on_frame
from .nowmean_ble import DITHER_MODES, Fit, UploadError, UploadResult, dither_e6, pack_e6, upload

if TYPE_CHECKING:
    from . import NowMeanConfigEntry

_LOGGER = logging.getLogger(__name__)

ATTR_IMAGE = "image"
ATTR_ROTATION = "rotation"
ATTR_DITHER_MODE = "dither_mode"
ATTR_FIT_MODE = "fit_mode"
ATTR_TONE_COMPRESSION = "tone_compression"


SCHEMA_UPLOAD_IMAGE = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_IMAGE): MediaSelector(MediaSelectorConfig(accept=["image/*"])),
        vol.Optional(ATTR_ROTATION, default=0): vol.All(vol.Coerce(int), vol.In([0, 90, 180, 270])),
        vol.Optional(ATTR_DITHER_MODE, default="burkes"): vol.In(list(DITHER_MODES)),
        vol.Optional(ATTR_FIT_MODE, default=Fit.CONTAIN.value): vol.All(
            vol.In([f.value for f in Fit]), vol.Coerce(Fit)
        ),
        vol.Optional(ATTR_TONE_COMPRESSION, default=0): vol.All(vol.Coerce(float), vol.Range(min=0.0, max=100.0)),
    }
)


def _decode(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return ImageOps.exif_transpose(image)


def _open(path: str) -> Image.Image:
    with open(path, "rb") as f:
        return _decode(f.read())


async def _async_load_image(hass: HomeAssistant, media: dict[str, Any]) -> Image.Image:
    """The selected picture: from the media source's own image, its file, or its URL."""
    content_id: str = media["media_content_id"]
    if async_get_media_image is not None and (image := await async_get_media_image(hass, content_id)) is not None:
        return await hass.async_add_executor_job(_decode, image.content)
    resolved = await async_resolve_media(hass, content_id, None)
    if resolved.path is not None:
        return await hass.async_add_executor_job(_open, str(resolved.path))
    url = resolved.url
    if not url.startswith(("http://", "https://")):
        url = get_url(hass) + sign_path(hass, url)
    try:
        async with async_get_clientsession(hass).get(url) as resp:
            resp.raise_for_status()
            data = await resp.read()
    except aiohttp.ClientError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="media_download_error",
            translation_placeholders={"error": str(err)},
        ) from err
    return await hass.async_add_executor_job(_decode, data)


def _render(image: Image.Image, width: int, height: int, call: ServiceCall) -> bytes:
    indices = dither_e6(
        image,
        width,
        height,
        fit=call.data[ATTR_FIT_MODE],
        rotation=call.data[ATTR_ROTATION],
        dither=call.data[ATTR_DITHER_MODE],
        tone=call.data[ATTR_TONE_COMPRESSION] / 100.0,
    )
    return pack_e6(indices)


async def _async_upload_image(call: ServiceCall) -> ServiceResponse:
    """Render the picture for the frame and send it."""
    hass = call.hass
    entry: NowMeanConfigEntry = entry_for_device(hass, call.data[ATTR_DEVICE_ID])
    address = entry.unique_id
    info = entry.runtime_data.coordinator.info
    if info is None:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_advertisement")
    if (reason := info.unsupported()) is not None:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key=reason.value, translation_placeholders={"model": info.model}
        )
    width, height = info.size  # type: ignore[misc]  # unsupported() checked it

    image = await _async_load_image(hass, call.data[ATTR_IMAGE])
    payload = await hass.async_add_executor_job(_render, image, width, height, call)

    async def work(connect: Connect) -> UploadResult:
        return await upload(connect, payload)

    try:
        result = await async_on_frame(hass, entry, work)
    except UploadError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="upload_error", translation_placeholders={"error": str(err)}
        ) from err

    _LOGGER.debug(
        "%s: %d bytes sent in %.1f s (attempt %d, MTU %d)",
        address,
        len(payload),
        result.seconds,
        result.attempts,
        result.mtu,
    )
    return {"attempts": result.attempts, "seconds": round(result.seconds, 1), "mtu": result.mtu, "bytes": len(payload)}


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    hass.services.async_register(
        DOMAIN,
        "upload_image",
        _async_upload_image,
        schema=SCHEMA_UPLOAD_IMAGE,
        supports_response=SupportsResponse.OPTIONAL,
    )

"""Render a picture for a NowMean frame: rotate, fit, dither onto the panel's inks, pack.

Dithering is OpenDisplay's epaper-dithering library (MIT) with a custom palette and no preprocessing, the same
recipe InkEasel ports to Kotlin, so a picture looks the same from either.
"""

from __future__ import annotations

from enum import StrEnum

from epaper_dithering import ColorPalette, DitherMode, dither_image
import numpy as np
from PIL import Image, ImageOps

# E6 (Spectra 6): the inks the vendor app dithers with (close to how they look, white is paper white 255) and
# their 4-bit device codes. The order is the palette index order.
E6_INKS: dict[str, tuple[int, int, int]] = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "yellow": (240, 224, 80),
    "red": (160, 32, 32),
    "blue": (80, 128, 184),
    "green": (95, 130, 78),
}
E6_CODES = np.array([0, 1, 2, 3, 5, 6], dtype=np.uint8)
E6_WHITE = 1  # palette index of white

# widths whose rows are sent as two halves: all left halves first, then all right halves
_E6_SPLIT_WIDTHS = (1200, 1600)


class Fit(StrEnum):
    """How a picture of another aspect ratio is placed (the names match OpenDisplay's fit modes)."""

    CONTAIN = "contain"  # whole picture, scaled, centred on white
    COVER = "cover"  # scaled to cover the panel, the overflow cropped
    STRETCH = "stretch"  # scaled to the panel, aspect ratio ignored
    CROP = "crop"  # not scaled, centre-cropped, on white if smaller


DITHER_MODES: dict[str, DitherMode] = {mode.name.lower(): mode for mode in DitherMode}


def rotate(image: Image.Image, degrees: int) -> Image.Image:
    """Turn the source picture clockwise by 0, 90, 180 or 270 degrees."""
    turns = {0: None, 90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}
    if degrees not in turns:
        raise ValueError(f"rotation {degrees} is not a multiple of 90")
    op = turns[degrees]
    return image if op is None else image.transpose(op)


def _flatten(image: Image.Image) -> Image.Image:
    """RGB, with any transparency laid on white."""
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        canvas = Image.new("RGB", rgba.size, (255, 255, 255))
        canvas.paste(rgba, mask=rgba.getchannel("A"))
        return canvas
    return image.convert("RGB")


def _place(image: Image.Image, width: int, height: int, fit: Fit) -> tuple[Image.Image, tuple[int, int]]:
    """The part of the panel the picture covers, and its top-left corner on the panel."""
    sw, sh = image.size
    if fit is Fit.STRETCH:
        return image.resize((width, height), Image.Resampling.LANCZOS), (0, 0)
    if fit is Fit.COVER:
        return ImageOps.fit(image, (width, height), Image.Resampling.LANCZOS), (0, 0)
    if fit is Fit.CROP:
        cw, ch = min(sw, width), min(sh, height)
        left, top = (sw - cw) // 2, (sh - ch) // 2
        return image.crop((left, top, left + cw, top + ch)), ((width - cw) // 2, (height - ch) // 2)
    scale = min(width / sw, height / sh)
    cw, ch = max(1, min(width, round(sw * scale))), max(1, min(height, round(sh * scale)))
    resized = image if (cw, ch) == (sw, sh) else image.resize((cw, ch), Image.Resampling.LANCZOS)
    return resized, ((width - cw) // 2, (height - ch) // 2)


def dither_e6(
    image: Image.Image,
    width: int,
    height: int,
    *,
    fit: Fit = Fit.CONTAIN,
    rotation: int = 0,
    dither: str = "burkes",
    tone: float = 0.0,
) -> np.ndarray:
    """Palette indices (height × width, uint8, E6_INKS order) of the picture as the panel will show it.

    Only the picture is dithered: the white bars around it (contain, crop) stay plain paper white, so no
    dithering error reaches them.
    """
    if dither not in DITHER_MODES:
        raise ValueError(f"unknown dither mode {dither!r}")
    picture, (x, y) = _place(rotate(_flatten(image), rotation), width, height, fit)
    palette = ColorPalette(colors=E6_INKS, accent="black")
    out = dither_image(
        picture,
        palette,
        mode=DITHER_MODES[dither],
        serpentine=True,
        exposure=1.0,
        saturation=1.0,
        shadows=0.0,
        highlights=0.0,
        tone=tone,
        gamut=0.0,
        dbs=None,
    )
    indices = np.full((height, width), E6_WHITE, dtype=np.uint8)
    indices[y : y + picture.height, x : x + picture.width] = np.asarray(out, dtype=np.uint8).reshape(
        picture.height, picture.width
    )
    return indices


def pack_e6(indices: np.ndarray) -> bytes:
    """4 bits per pixel, left pixel in the high nibble, row-major from the top-left; split for 1200 and 1600 wide."""
    width = indices.shape[1]
    if width % 2:
        raise ValueError("E6 width must be even")
    codes = E6_CODES[indices]
    parts = [codes[:, : width // 2], codes[:, width // 2 :]] if width in _E6_SPLIT_WIDTHS else [codes]
    return b"".join(((p[:, 0::2] << 4) | p[:, 1::2]).astype(np.uint8).tobytes() for p in parts)


def preview(indices: np.ndarray) -> Image.Image:
    """An RGB image of palette indices, in the inks' colours."""
    lut = np.array(list(E6_INKS.values()), dtype=np.uint8)
    return Image.fromarray(lut[indices], "RGB")

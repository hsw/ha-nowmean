"""Render a picture for a NowMean frame: rotate, fit, dither onto the panel's inks, pack.

Dithering is OpenDisplay's epaper-dithering library (MIT) with a custom palette and no preprocessing, the same
recipe InkEasel ports to Kotlin, so a picture looks the same from either.

Both epaper-dithering 6.x and 7.x are supported: Home Assistant's own image ships whichever its OpenDisplay
integration pins (6.1.1 up to 2026.11, 7.0.1 from 2026.12), and requiring the other would make Home Assistant
replace it in the shared environment.
"""

from __future__ import annotations

from enum import StrEnum

from epaper_dithering import DitherMode, dither_image
from PIL import Image, ImageOps

try:  # epaper-dithering 7.x
    from epaper_dithering import DitherOptions, Palette

    ColorPalette = None
except ImportError:  # 6.x
    from epaper_dithering import ColorPalette

    DitherOptions = Palette = None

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
E6_CODES = (0, 1, 2, 3, 5, 6)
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


def _make_palette():
    """The inks as the installed epaper-dithering wants them.

    7.x: unnamed entries, as in 6.x, where a custom palette has no inks a colour can ask for (named inks would
    snap and anchor exact colours to them, which 6.x never did). White is 255, so 7.x's normalisation to the
    panel's white changes nothing.
    """
    if Palette is None:
        return ColorPalette(colors=E6_INKS, accent="black")
    return Palette.from_srgb([(rgb, None, None) for rgb in E6_INKS.values()])


_PALETTE = _make_palette()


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
) -> Image.Image:
    """An "L" image of palette indices (E6_INKS order), width × height, of the picture as the panel will show it.

    Only the picture is dithered: the white bars around it (contain, crop) stay plain paper white, so no
    dithering error reaches them.
    """
    if dither not in DITHER_MODES:
        raise ValueError(f"unknown dither mode {dither!r}")
    picture, (x, y) = _place(rotate(_flatten(image), rotation), width, height, fit)
    options = {
        "mode": DITHER_MODES[dither],
        "serpentine": True,
        "exposure": 1.0,
        "saturation": 1.0,
        "shadows": 0.0,
        "highlights": 0.0,
        "tone": tone,
        "gamut": 0.0,
        "dbs": None,
    }
    if DitherOptions is None:
        out = dither_image(picture, _PALETTE, **options)
    else:
        out = dither_image(picture, _PALETTE, DitherOptions(**options))
    indices = Image.new("L", (width, height), E6_WHITE)
    indices.paste(Image.frombytes("L", out.size, out.tobytes()), (x, y))  # the "P" result's bytes are the indices
    return indices


_TO_CODE = list(E6_CODES) + [E6_CODES[E6_WHITE]] * (256 - len(E6_CODES))


def pack_e6(indices: Image.Image) -> bytes:
    """4 bits per pixel, left pixel in the high nibble, row-major from the top-left; split for 1200 and 1600 wide.

    Pillow's "P;4" raw packer writes two pixels per byte, the left one in the high nibble, each row starting on a
    new byte (every E6 width is even, so rows never share a byte). Older Pillow has no "L;4" packer, so the codes
    go through a "P" image.
    """
    width, height = indices.size
    if width % 2:
        raise ValueError("E6 width must be even")
    codes = Image.frombytes("P", indices.size, indices.point(_TO_CODE).tobytes())
    if width in _E6_SPLIT_WIDTHS:
        half = width // 2
        parts = [codes.crop((0, 0, half, height)), codes.crop((half, 0, width, height))]
    else:
        parts = [codes]
    return b"".join(p.tobytes("raw", "P;4") for p in parts)


def preview(indices: Image.Image) -> Image.Image:
    """An RGB image of palette indices, in the inks' colours."""
    image = Image.frombytes("P", indices.size, indices.tobytes())
    image.putpalette([c for rgb in E6_INKS.values() for c in rgb])
    return image.convert("RGB")

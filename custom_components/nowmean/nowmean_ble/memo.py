"""The memo strip of the secondary screen: text rendered as a 296×40 black-and-white bitmap.

Like the vendor app: black text on white in a 296×34 area, at most two lines, no dithering, then 4 white rows above
and 2 below. The bitmap goes column by column from the right (x = 295 down to 0), each column top to bottom
(y = 0..39), one bit per pixel, 0 black and 1 white, most significant bit first: 1,480 bytes.
"""

from __future__ import annotations

from enum import StrEnum
from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .protocol import MEMO_BYTES, MEMO_HEIGHT, MEMO_WIDTH

TEXT_HEIGHT = 34
PAD_TOP = 4
FONT_FILE = Path(__file__).parent / "fonts" / "DejaVuSans-subset.ttf"  # Latin, Cyrillic and common signs
ONE_LINE_SIZE = 18
TWO_LINE_SIZE = 14
MARGIN = 2


class Align(StrEnum):
    """Where the text sits in the strip."""

    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"


@cache
def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_FILE), size)


def _width(text: str, font: ImageFont.FreeTypeFont) -> float:
    return font.getlength(text)


def _fit(text: str, font: ImageFont.FreeTypeFont, width: int) -> str:
    """The text cut with an ellipsis so it fits the width."""
    if _width(text, font) <= width:
        return text
    while text and _width(text + "…", font) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def _wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str]:
    """Up to two lines: explicit line breaks first, then word wrap; anything left over ends in an ellipsis."""
    lines: list[str] = []
    for paragraph in text.splitlines() or [""]:
        words = paragraph.split()
        line = ""
        for word in words:
            candidate = f"{line} {word}" if line else word
            if _width(candidate, font) <= width or not line:
                line = candidate
            else:
                lines.append(line)
                line = word
        lines.append(line)
    if len(lines) > 2:
        lines = [lines[0], " ".join(lines[1:])]
    return [_fit(line, font, width) for line in lines]


def render_memo(text: str, align: Align = Align.CENTER) -> Image.Image:
    """The strip as a 296×40 "1" image: black text on white."""
    text = " ".join(text.split("\t")).strip()
    width = MEMO_WIDTH - 2 * MARGIN
    strip = Image.new("L", (MEMO_WIDTH, MEMO_HEIGHT), 255)
    if text:
        one = _font(ONE_LINE_SIZE)
        lines = [text] if "\n" not in text and _width(text, one) <= width else None
        font = one if lines else _font(TWO_LINE_SIZE)
        if lines is None:
            lines = _wrap(text, font, width)
        draw = ImageDraw.Draw(strip)
        draw.fontmode = "1"  # no anti-aliasing: the panel has two inks
        ascent, descent = font.getmetrics()
        line_height = ascent + descent
        top = PAD_TOP + (TEXT_HEIGHT - line_height * len(lines)) // 2
        for i, line in enumerate(lines):
            w = _width(line, font)
            x = {Align.LEFT: MARGIN, Align.RIGHT: MEMO_WIDTH - MARGIN - w}.get(align, (MEMO_WIDTH - w) / 2)
            draw.text((round(x), top + i * line_height), line, font=font, fill=0)
    return strip.point(lambda v: 255 if v >= 128 else 0).convert("1")


def pack_memo(strip: Image.Image) -> bytes:
    """Column by column from the right, each top to bottom, MSB first, 1 = white.

    Turned 90° counter-clockwise, the strip's rows are its columns from the right, each running top to bottom, and
    Pillow packs a "1" image MSB first with 1 for white: exactly the frame's order (40 bits = 5 whole bytes a row).
    """
    if strip.size != (MEMO_WIDTH, MEMO_HEIGHT):
        raise ValueError(f"memo strip must be {MEMO_WIDTH}×{MEMO_HEIGHT}")
    data = strip.convert("1").transpose(Image.Transpose.ROTATE_90).tobytes()
    assert len(data) == MEMO_BYTES
    return data

"""NowMean advertisement: manufacturer data with company ID 0xABC8.

Bit 7 is the most significant bit. b0..b2 are mandatory, b3 is optional:

- b0 bits 7..4: colour type (0 BW, 1 BWR, 2 BWY, 3 E4, 4 E6, 5 E7, 6 BP; anything else reads as BWR)
- b0 bits 3..0: panel type (1 A, 2 AB, 3 TA; anything else reads as AB)
- b1 bits 4..0: resolution code (RESOLUTIONS); bits 7..5: rotation (0 0°, 1 90°, 2 180°, 3 270°)
- b2 bit 7: safe mode; bits 6..0: battery in percent
- b3 bits 6..0: firmware version (absent on some firmware)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

COMPANY_ID = 0xABC8
SERVICE_UUID = "0000ffbb-0000-1000-8000-00805f9b34fb"


class Colour(StrEnum):
    """Colour types; the value is what the frame's model name shows."""

    BW = "BW"
    BWR = "BWR"
    BWY = "BWY"
    E4 = "E4"
    E6 = "E6"
    E7 = "E7"
    BP = "BP"


_COLOURS = {0: Colour.BW, 1: Colour.BWR, 2: Colour.BWY, 3: Colour.E4, 4: Colour.E6, 5: Colour.E7, 6: Colour.BP}
_PANELS = {1: "A", 2: "AB", 3: "TA"}

# resolution code -> (width, height): the image size the frame takes, whatever the rotation
RESOLUTIONS: dict[int, tuple[int, int]] = {
    0x01: (200, 200),
    0x02: (122, 250),
    0x03: (128, 296),
    0x04: (152, 296),
    0x05: (184, 384),
    0x06: (400, 300),
    0x07: (648, 480),
    0x08: (800, 480),
    0x09: (960, 640),
    0x10: (960, 672),
    0x11: (1440, 600),
    0x12: (1360, 480),
    0x13: (1024, 600),
    0x14: (1200, 1600),
}


class Unsupported(StrEnum):
    """Why a frame cannot take a picture from this integration."""

    COLOUR = "unsupported_colour"
    PANEL = "unsupported_panel"
    ROTATION = "unsupported_rotation"
    RESOLUTION = "unsupported_resolution"


@dataclass(frozen=True, slots=True)
class FrameInfo:
    """What one advertisement says about the frame."""

    colour: Colour
    panel: str
    resolution_code: int
    rotation: int | None  # degrees; None for the codes 4..7, whose meaning is unknown
    safe_mode: bool
    battery: int
    firmware: int | None

    @property
    def size(self) -> tuple[int, int] | None:
        """(width, height), or None for an unknown resolution code."""
        return RESOLUTIONS.get(self.resolution_code)

    @property
    def model(self) -> str:
        """A model name for the device registry, e.g. "1024×600 E6"."""
        size = self.size
        dims = f"{size[0]}×{size[1]}" if size else f"resolution {self.resolution_code:#04x}"
        return f"{dims} {self.colour}"

    def unsupported(self) -> Unsupported | None:
        """The reason this integration cannot send to the frame, or None if it can.

        Only E6 (Spectra 6) is sent for now: it is the type verified on hardware. Panel type A is refused as
        the vendor app does; any rotation but 0° is refused because whether such a frame rotates the image
        itself is unknown.
        """
        if self.size is None:
            return Unsupported.RESOLUTION
        if self.panel == "A":
            return Unsupported.PANEL
        if self.rotation != 0:
            return Unsupported.ROTATION
        if self.colour is not Colour.E6:
            return Unsupported.COLOUR
        return None


def parse(data: bytes) -> FrameInfo | None:
    """Parse the bytes after the company ID; None if they are too short."""
    if len(data) < 3:
        return None
    b0, b1, b2 = data[0], data[1], data[2]
    rot = b1 >> 5
    return FrameInfo(
        colour=_COLOURS.get(b0 >> 4, Colour.BWR),
        panel=_PANELS.get(b0 & 0x0F, "AB"),
        resolution_code=b1 & 0x1F,
        rotation=rot * 90 if rot < 4 else None,
        safe_mode=bool(b2 & 0x80),
        battery=b2 & 0x7F,
        firmware=data[3] & 0x7F if len(data) > 3 else None,
    )

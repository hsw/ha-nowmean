"""NowMean e-paper frames over BLE: advertisement, protocol, rendering and upload.

Free of Home Assistant imports, so it runs and is tested on its own (and can move to its own package later).
"""

from .advert import COMPANY_ID, SERVICE_UUID, Colour, FrameInfo, Unsupported, parse
from .memo import Align, pack_memo, render_memo
from .render import DITHER_MODES, Fit, dither_e6, pack_e6, preview
from .uploader import DRAW_S, DrawGate, UploadError, UploadResult, set_clock, upload

__all__ = [
    "COMPANY_ID",
    "DITHER_MODES",
    "DRAW_S",
    "SERVICE_UUID",
    "Align",
    "Colour",
    "DrawGate",
    "Fit",
    "FrameInfo",
    "Unsupported",
    "UploadError",
    "UploadResult",
    "dither_e6",
    "pack_e6",
    "pack_memo",
    "parse",
    "preview",
    "render_memo",
    "set_clock",
    "upload",
]

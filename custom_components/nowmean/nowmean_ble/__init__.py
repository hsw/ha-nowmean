"""NowMean e-paper frames over BLE: advertisement, protocol, rendering and upload.

Free of Home Assistant imports, so it runs and is tested on its own (and can move to its own package later).
"""

from .advert import COMPANY_ID, SERVICE_UUID, Colour, FrameInfo, Unsupported, parse
from .render import DITHER_MODES, Fit, dither_e6, pack_e6, preview
from .uploader import DRAW_S, DrawGate, UploadError, UploadResult, upload

__all__ = [
    "COMPANY_ID",
    "DITHER_MODES",
    "DRAW_S",
    "SERVICE_UUID",
    "Colour",
    "DrawGate",
    "Fit",
    "FrameInfo",
    "Unsupported",
    "UploadError",
    "UploadResult",
    "dither_e6",
    "pack_e6",
    "parse",
    "preview",
    "upload",
]

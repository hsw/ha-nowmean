"""NowMean BLE frames (app -> frame, written to FFE1).

Every message is one frame: SOF LEN OP payload CA, total = len(payload) + 4; SOF is AE, or AF when the total is
256 or more (AF carries bit 8 of the length); LEN = total & 0xFF. A frame never exceeds MTU - 3.

An upload is a start frame, N data frames and an end frame. The frame has no flow control, no CRC and no
per-packet acknowledgement: on a gap in the data indices it drops the link about a second later and does not
draw the image. It draws once the link drops, which takes about 27 s.
"""

from __future__ import annotations

SERVICE = "0000ffe0-0000-1000-8000-00805f9b34fb"
WRITE_CHAR = "0000ffe1-0000-1000-8000-00805f9b34fb"  # app -> frame
STATUS_CHAR = "0000ffe2-0000-1000-8000-00805f9b34fb"  # frame -> app notifications: 01 <battery %> <lzo flag>

OP_START = 0x01
OP_DATA = 0x02
OP_END = 0x04

MAX_MTU = 512  # the largest frame an AF header can describe is 511 bytes; MTU 512 gives 509-byte frames
FRAMING = 9  # 3 bytes of ATT header + 3 of header, 2 of index and 1 of tail


def frame(op: int, payload: bytes) -> bytes:
    """Wrap a payload: SOF LEN OP payload CA."""
    total = len(payload) + 4
    if total > 511:
        raise ValueError(f"frame of {total} bytes is too long")
    return bytes((0xAF if total >= 256 else 0xAE, total & 0xFF, op)) + payload + b"\xca"


def start_frame(marker: int = 0) -> bytes:
    """Image start: 00 MK ST 00 CF 01 with ST = 00 and CF = 00 (raw, never LZO)."""
    return frame(OP_START, bytes((0x00, marker, 0x00, 0x00, 0x00, 0x01)))


def chunk_size(mtu: int) -> int:
    """Payload bytes per data frame for an ATT MTU (any MTU above 23 works)."""
    return min(mtu, MAX_MTU) - FRAMING


def data_frames(payload: bytes, mtu: int) -> list[bytes]:
    """Data frames: frame k carries payload[k*CHUNK:(k+1)*CHUNK] and the index k + 2 (u16, big-endian)."""
    size = chunk_size(mtu)
    if size <= 0:
        raise ValueError(f"MTU {mtu} is too small")
    count = -(-len(payload) // size)
    if count + 2 > 0xFFFF:
        raise ValueError("payload needs more than 65533 data frames")
    return [frame(OP_DATA, payload[k * size : (k + 1) * size] + (k + 2).to_bytes(2, "big")) for k in range(count)]


def end_frame(count: int) -> bytes:
    """Image end after `count` data frames: the index count + 2."""
    return frame(OP_END, (count + 2).to_bytes(2, "big"))


# --- secondary screen: clock and memo strip ------------------------------------------------------------------------
#
# Frames with a 2.9" black-and-white secondary screen (296×128) draw a clock and date on it themselves, from a
# clock the app sets. An optional memo strip of text shares that screen: the app renders it as a 296×40 bitmap.
# Setting the clock (and the memo) redraws the secondary screen only, after the link drops.

OP_COMMAND = 0x05
OP_TIME = 0xDA
OP_MEMO = 0xDB

MEMO_WIDTH = 296
MEMO_HEIGHT = 40
MEMO_BYTES = MEMO_WIDTH * MEMO_HEIGHT // 8  # 1,480


def command_frame(text: str) -> bytes:
    """An ASCII command, e.g. CMD5 ("ready for bulk data?"): AE 08 05 43 4D 44 35 CA."""
    return frame(OP_COMMAND, text.encode("ascii"))


def time_frame(
    year: int, month: int, day: int, hour: int, minute: int, second: int, *, english: bool = True, memo: bool = False
) -> bytes:
    """Set the clock to local time: YY_HI YY_LO MM DD hh mm ss LANG MEMO, binary (not BCD), no time zone.

    LANG 1 shows the clock in English, 0 in Chinese (with the lunar date); MEMO 1 shows the memo strip sent just
    before. Written without response; the frame does not reply.
    """
    body = year.to_bytes(2, "big") + bytes((month, day, hour, minute, second, int(english), int(memo)))
    return frame(OP_TIME, body)


def memo_frames(bitmap: bytes, mtu: int) -> list[bytes]:
    """The memo bitmap zero-padded to a multiple of 16 and cut into frames of floor16(MTU - 7) bytes, no index.

    Each frame is written with response, in order.
    """
    if len(bitmap) != MEMO_BYTES:
        raise ValueError(f"memo bitmap must be {MEMO_BYTES} bytes")
    data = bitmap + bytes(-len(bitmap) % 16)
    size = (min(mtu, MAX_MTU) - 7) // 16 * 16
    if size <= 0:
        raise ValueError(f"MTU {mtu} is too small")
    return [frame(OP_MEMO, data[i : i + size]) for i in range(0, len(data), size)]

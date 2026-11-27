"""Send a packed image to a NowMean frame over a connected bleak client.

Pacing follows InkEasel (docs/protocol.md there): the start and data frames are written without response, no
faster than one frame per 12 ms, and every 8th data frame is written with response so the stack's queue stays
bounded on a slow link. The end frame is written with response; the frame acknowledges it as soon as the data
is in, before it draws. If that path fails, the whole image is sent again with every frame acknowledged.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
import logging
import time
from typing import TYPE_CHECKING
import warnings

from .protocol import (
    STATUS_CHAR,
    WRITE_CHAR,
    command_frame,
    data_frames,
    end_frame,
    memo_frames,
    start_frame,
    time_frame,
)

if TYPE_CHECKING:
    from bleak import BleakClient

_LOGGER = logging.getLogger(__name__)

PACE_S = 0.012
ACK_EVERY = 8
END_TIMEOUT_S = 40.0
LINGER_S = 1.0  # after the end acknowledgement, before closing the link (the frame draws once it drops)
RETRY_DELAY_S = 2.0
DRAW_S = 35.0  # the frame is busy drawing for about 27 s after the link drops; this is the margin InkEasel keeps


class UploadError(Exception):
    """The frame did not take the image."""


@dataclass(frozen=True, slots=True)
class UploadResult:
    """How the upload went."""

    attempts: int
    mtu: int
    frames: int
    seconds: float


async def mtu_of(client: BleakClient) -> int:
    """The connection's ATT MTU.

    On BlueZ bleak does not know the MTU until it is acquired (it reports the default 23 and warns), and the
    characteristic's write size it reads can be stale, so acquire it explicitly where the backend can.
    """
    backend = getattr(client, "_backend", None)
    if backend is not None and getattr(backend, "_mtu_size", 0) is None and hasattr(backend, "_acquire_mtu"):
        try:
            await backend._acquire_mtu()
        except Exception:
            _LOGGER.debug("could not acquire the MTU", exc_info=True)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return client.mtu_size


@dataclass(slots=True)
class _Attempt:
    end_sent: bool = False


async def _send(client: BleakClient, payload: bytes, *, acked: bool, state: _Attempt) -> tuple[int, int]:
    """One attempt over an open link; returns (mtu, data frame count)."""
    mtu = await mtu_of(client)
    char = client.services.get_characteristic(WRITE_CHAR)
    if char is None:
        raise UploadError("the frame has no FFE1 characteristic")
    frames = data_frames(payload, mtu)
    _LOGGER.debug("MTU %d, %d data frames, %s", mtu, len(frames), "all acknowledged" if acked else "fast path")

    if client.services.get_characteristic(STATUS_CHAR) is not None:
        try:
            await client.start_notify(STATUS_CHAR, lambda _c, data: _LOGGER.debug("status %s", data.hex(" ")))
        except Exception:
            _LOGGER.debug("could not enable status notifications", exc_info=True)

    await client.write_gatt_char(char, start_frame(), response=acked)
    last = time.monotonic()
    for k, data in enumerate(frames):
        if not acked:
            wait = PACE_S - (time.monotonic() - last)
            if wait > 0:
                await asyncio.sleep(wait)
            last = time.monotonic()
        await client.write_gatt_char(char, data, response=acked or k % ACK_EVERY == ACK_EVERY - 1)
    state.end_sent = True
    async with asyncio.timeout(END_TIMEOUT_S):
        await client.write_gatt_char(char, end_frame(len(frames)), response=True)
    await asyncio.sleep(LINGER_S)
    return mtu, len(frames)


async def upload(
    connect: Callable[[], AbstractAsyncContextManager[BleakClient]],
    payload: bytes,
) -> UploadResult:
    """Send `payload` (a packed image) in at most two attempts, each on a new link from `connect()`.

    The first attempt takes the fast path, the second acknowledges every frame. A failure after the end frame
    went out waits for the frame to finish drawing before the second attempt.
    """
    t0 = time.monotonic()
    errors: list[BaseException] = []
    state = _Attempt()
    for attempt, acked in enumerate((False, True), start=1):
        if attempt > 1:
            await asyncio.sleep(DRAW_S if state.end_sent else RETRY_DELAY_S)
            state = _Attempt()
        try:
            async with connect() as client:
                mtu, count = await _send(client, payload, acked=acked, state=state)
        except asyncio.CancelledError:
            raise
        except Exception as err:
            _LOGGER.debug("attempt %d failed: %r", attempt, err)
            errors.append(err)
            continue
        return UploadResult(attempt, mtu, count, time.monotonic() - t0)
    raise UploadError(f"upload failed after {len(errors)} attempts: {errors[-1]!r}") from errors[-1]


class DrawGate:
    """Spaces uploads to one frame: the next starts no earlier than DRAW_S after the previous was handed over.

    A picture sent while the frame is still drawing the previous one is not drawn properly, and nothing on the
    link says when drawing ends.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic, seconds: float | None = None) -> None:
        self._clock = clock
        self._seconds = DRAW_S if seconds is None else seconds
        self._ready_at = 0.0
        self.lock = asyncio.Lock()

    def wait_time(self) -> float:
        """Seconds until the frame is free."""
        return max(0.0, self._ready_at - self._clock())

    def handed_over(self) -> None:
        """An image went out (whether or not the last attempt succeeded, the frame may be drawing)."""
        self._ready_at = self._clock() + self._seconds


MEMO_WRITE_TIMEOUT_S = 5.0
FLUSH_S = 0.5  # after the unacknowledged time frame, before closing the link


async def _set_clock(client: BleakClient, when: datetime, memo: bytes | None, english: bool) -> None:
    char = client.services.get_characteristic(WRITE_CHAR)
    if char is None:
        raise UploadError("the frame has no FFE1 characteristic")
    if memo is not None:
        mtu = await mtu_of(client)
        await client.write_gatt_char(char, command_frame("CMD5"), response=False)
        ready = await client.read_gatt_char(char)
        if len(ready) < 2 or ready[1] != 0x01:
            raise UploadError(f"the frame is not ready for the memo (FFE1 reads {bytes(ready).hex(' ')})")
        for data in memo_frames(memo, mtu):
            async with asyncio.timeout(MEMO_WRITE_TIMEOUT_S):
                await client.write_gatt_char(char, data, response=True)
    else:
        await asyncio.sleep(0.2)  # the vendor app's pause before the time frame when there is no memo
    frame = time_frame(
        when.year, when.month, when.day, when.hour, when.minute, when.second, english=english, memo=memo is not None
    )
    await client.write_gatt_char(char, frame, response=False)
    await asyncio.sleep(FLUSH_S)


async def set_clock(
    connect: Callable[[], AbstractAsyncContextManager[BleakClient]],
    now: Callable[[], datetime],
    *,
    memo: bytes | None = None,
    english: bool = True,
) -> int:
    """Set the frame's clock to `now()` (local time), with the memo strip if given; returns the attempt count.

    `now` is read only once the link is up, so the time is not stale by the time it is sent. Without a memo the
    strip is hidden. The frame redraws its secondary screen once the link drops.
    """
    errors: list[BaseException] = []
    for attempt in (1, 2):
        if attempt > 1:
            await asyncio.sleep(RETRY_DELAY_S)
        try:
            async with connect() as client:
                await _set_clock(client, now(), memo, english)
        except asyncio.CancelledError:
            raise
        except Exception as err:
            _LOGGER.debug("clock attempt %d failed: %r", attempt, err)
            errors.append(err)
            continue
        return attempt
    raise UploadError(f"setting the clock failed after {len(errors)} attempts: {errors[-1]!r}") from errors[-1]

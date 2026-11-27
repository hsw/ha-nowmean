from contextlib import asynccontextmanager
from datetime import datetime

from PIL import Image
import pytest

from nowmean_ble import uploader as up
from nowmean_ble.memo import Align, pack_memo, render_memo
from nowmean_ble.protocol import MEMO_BYTES, WRITE_CHAR, command_frame, memo_frames, time_frame


def test_time_frame_matches_the_vendor_app():
    # 2026-10-29 17:48:05, English, memo off (observed on the real frame)
    assert time_frame(2026, 10, 29, 17, 48, 5).hex(" ") == "ae 0d da 07 ea 0a 1d 11 30 05 01 00 ca"
    assert time_frame(2026, 10, 29, 17, 48, 5, english=False, memo=True)[-3:] == bytes((0x00, 0x01, 0xCA))


def test_cmd5():
    assert command_frame("CMD5").hex(" ") == "ae 08 05 43 4d 44 35 ca"


def test_memo_frames_at_mtu_512_and_23():
    frames = memo_frames(bytes(MEMO_BYTES), 512)
    assert [len(f) for f in frames] == [500, 500, 500]  # 1,488 padded bytes in chunks of 496
    assert frames[0][:3] == bytes((0xAF, 0xF4, 0xDB))
    assert sum(len(f) - 4 for f in memo_frames(bytes(MEMO_BYTES), 23)) == 1488


def test_memo_bit_order():
    strip = Image.new("1", (296, 40), 1)
    strip.putpixel((295, 0), 0)  # top-right pixel black: the first bit
    strip.putpixel((0, 39), 0)  # bottom-left pixel black: the last bit
    data = pack_memo(strip)
    assert len(data) == 1480
    assert data[0] == 0x7F and data[-1] == 0xFE
    assert set(data[1:-1]) == {0xFF}


def test_rendered_memo_fits_the_strip():
    blank = pack_memo(render_memo(""))
    assert set(blank) == {0xFF}
    for text in ("Hello", "Привет, NowMean! 12:34", "Очень длинный текст " * 10, "two\nlines\nthree"):
        strip = render_memo(text, Align.LEFT)
        assert strip.size == (296, 40)
        rows = [y for y in range(40) if any(strip.getpixel((x, y)) == 0 for x in range(296))]
        assert rows and min(rows) >= 4 and max(rows) <= 37  # inside the 34-row text area


class Client:
    def __init__(self, ready=b"\x00\x01"):
        self.services = self
        self.mtu_size = 512
        self.ops = []
        self.ready = ready

    def get_characteristic(self, uuid):
        return uuid if uuid == WRITE_CHAR else None

    async def write_gatt_char(self, _c, data, response):
        self.ops.append((bytes(data)[2], response))

    async def read_gatt_char(self, _c):
        self.ops.append(("read", None))
        return self.ready


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(up, "FLUSH_S", 0)
    monkeypatch.setattr(up, "RETRY_DELAY_S", 0)


def connect_to(*clients):
    queue = list(clients)

    @asynccontextmanager
    async def connect():
        yield queue.pop(0)

    return connect


async def test_clock_with_memo():
    client = Client()
    now = datetime(2026, 11, 28, 0, 35, 0)
    assert await up.set_clock(connect_to(client), lambda: now, memo=bytes(MEMO_BYTES)) == 1
    assert client.ops == [(0x05, False), ("read", None), (0xDB, True), (0xDB, True), (0xDB, True), (0xDA, False)]


async def test_clock_without_memo():
    client = Client()
    await up.set_clock(connect_to(client), lambda: datetime(2026, 1, 1))
    assert client.ops == [(0xDA, False)]


async def test_frame_not_ready_for_the_memo_is_retried_then_fails():
    with pytest.raises(up.UploadError, match="not ready"):
        await up.set_clock(connect_to(Client(b"\x01\x00"), Client(b"\x01\x00")), datetime.now, memo=bytes(1480))

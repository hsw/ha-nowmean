import asyncio
from contextlib import asynccontextmanager

import pytest

from nowmean_ble import uploader as up
from nowmean_ble.protocol import STATUS_CHAR, WRITE_CHAR


class Services:
    def get_characteristic(self, uuid):
        return uuid if uuid in (WRITE_CHAR, STATUS_CHAR) else None


class FakeClient:
    def __init__(self, fail_at=None, mtu=512):
        self.services = Services()
        self.mtu_size = mtu
        self.writes = []
        self.fail_at = fail_at

    async def start_notify(self, *_):
        pass

    async def write_gatt_char(self, _char, data, response):
        if self.fail_at is not None and len(self.writes) == self.fail_at:
            raise OSError("link lost")
        self.writes.append((bytes(data), response))


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(up, "PACE_S", 0)
    monkeypatch.setattr(up, "LINGER_S", 0)
    monkeypatch.setattr(up, "RETRY_DELAY_S", 0)
    monkeypatch.setattr(up, "DRAW_S", 0)


def connector(*clients):
    queue = list(clients)

    @asynccontextmanager
    async def connect():
        yield queue.pop(0)

    return connect


def test_fast_path_acks_every_eighth_frame_and_the_end():
    client = FakeClient()
    result = asyncio.run(up.upload(connector(client), bytes(503 * 20)))
    assert result.attempts == 1 and result.frames == 20 and result.mtu == 512
    ops = [d[2] for d, _ in client.writes]
    assert ops == [0x01] + [0x02] * 20 + [0x04]
    acks = [r for _, r in client.writes]
    assert acks[0] is False and acks[-1] is True
    assert [k for k, (_, r) in enumerate(client.writes[1:-1]) if r] == [7, 15]


def test_second_attempt_acknowledges_everything():
    first, second = FakeClient(fail_at=5), FakeClient()
    result = asyncio.run(up.upload(connector(first, second), bytes(503 * 20)))
    assert result.attempts == 2
    assert all(r for _, r in second.writes)
    assert len(second.writes) == 22


def test_two_failures_raise():
    with pytest.raises(up.UploadError):
        asyncio.run(up.upload(connector(FakeClient(fail_at=1), FakeClient(fail_at=1)), bytes(1000)))


def test_draw_gate():
    now = [100.0]
    gate = up.DrawGate(clock=lambda: now[0], seconds=35.0)
    assert gate.wait_time() == 0
    gate.handed_over()
    now[0] += 10
    assert gate.wait_time() == pytest.approx(25.0)
    now[0] += 30
    assert gate.wait_time() == 0

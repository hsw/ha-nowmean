import pytest

from nowmean_ble.protocol import chunk_size, data_frames, end_frame, frame, start_frame


def test_start_frame():
    assert start_frame().hex(" ") == "ae 0a 01 00 00 00 00 00 01 ca"


def test_end_frame_carries_count_plus_two():
    assert end_frame(611).hex(" ") == "ae 06 04 02 65 ca"


def test_long_frames_use_af():
    f = frame(0x02, bytes(505))
    assert len(f) == 509 and f[:3] == bytes((0xAF, 0xFD, 0x02)) and f[-1] == 0xCA


def test_frame_limit():
    with pytest.raises(ValueError):
        frame(0x02, bytes(508))


def test_observed_e6_upload_at_mtu_512():
    payload = bytes(range(256)) * 1200  # 307,200 bytes: 1024×600 E6
    frames = data_frames(payload, 512)
    assert chunk_size(512) == 503
    assert len(frames) == 611
    assert frames[0][:3] == bytes((0xAF, 0xFD, 0x02))
    assert frames[0][-3:] == bytes((0x00, 0x02, 0xCA))
    assert frames[-1][-3:] == bytes((0x02, 0x64, 0xCA))  # index 612
    assert len(frames[-1]) == 370 + 6
    body = b"".join(f[3:-3] for f in frames)
    assert body == payload


def test_mtu_is_capped_and_small_mtus_work():
    assert chunk_size(517) == 503
    assert chunk_size(23) == 14
    frames = data_frames(bytes(100), 23)
    assert len(frames) == 8 and all(len(f) <= 20 for f in frames)

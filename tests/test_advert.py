from nowmean_ble.advert import Colour, Unsupported, parse


def test_observed_e6_frame():
    info = parse(bytes.fromhex("43136415"))
    assert info is not None
    assert info.colour is Colour.E6
    assert info.panel == "TA"
    assert info.size == (1024, 600)
    assert info.rotation == 0
    assert not info.safe_mode
    assert info.battery == 100
    assert info.firmware == 21
    assert info.model == "1024×600 E6"
    assert info.unsupported() is None


def test_short_data_is_ignored():
    assert parse(b"\x43\x13") is None


def test_firmware_is_optional():
    info = parse(bytes.fromhex("431364"))
    assert info is not None and info.firmware is None


def test_unknown_values_fall_back_like_the_vendor_app():
    info = parse(bytes([0xF7, 0x13, 0x64]))
    assert info is not None
    assert info.colour is Colour.BWR
    assert info.panel == "AB"


def test_safe_mode_and_battery_share_a_byte():
    info = parse(bytes([0x43, 0x13, 0x80 | 37]))
    assert info is not None and info.safe_mode and info.battery == 37


def test_reasons_to_refuse():
    assert parse(bytes([0x41, 0x13, 0x64])).unsupported() is Unsupported.PANEL
    assert parse(bytes([0x43, 0x13 | 0x20, 0x64])).unsupported() is Unsupported.ROTATION
    assert parse(bytes([0x43, 0x13 | 0x80, 0x64])).unsupported() is Unsupported.ROTATION  # rotation code 4: unknown
    assert parse(bytes([0x43, 0x1F, 0x64])).unsupported() is Unsupported.RESOLUTION
    assert parse(bytes([0x13, 0x13, 0x64])).unsupported() is Unsupported.COLOUR  # BWR
    assert parse(bytes([0x33, 0x13, 0x64])).unsupported() is Unsupported.COLOUR  # E4


def test_rotation_bits():
    assert parse(bytes([0x43, 0x13 | 0x40, 0x64])).rotation == 180
    assert parse(bytes([0x43, 0x13 | 0x60, 0x64])).rotation == 270
    assert parse(bytes([0x43, 0x13 | 0xE0, 0x64])).rotation is None

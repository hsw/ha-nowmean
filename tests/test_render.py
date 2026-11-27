from PIL import Image

from nowmean_ble.render import E6_INKS, E6_WHITE, Fit, dither_e6, pack_e6, preview, rotate


def values(idx: Image.Image, box=None) -> set[int]:
    """The palette indices present in a region."""
    return set((idx.crop(box) if box else idx).tobytes())


def solid(w, h, rgb):
    return Image.new("RGB", (w, h), rgb)


def test_pure_inks_map_to_their_device_codes():
    names = list(E6_INKS)
    img = Image.new("RGB", (12, 2))
    img.putdata([E6_INKS[names[x // 2]] for x in range(12)] * 2)
    idx = dither_e6(img, 12, 2, fit=Fit.STRETCH)
    assert list(idx.tobytes()[:12]) == [0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
    packed = pack_e6(idx)
    assert packed[:6] == bytes((0x00, 0x11, 0x22, 0x33, 0x55, 0x66))


def test_full_frame_size():
    idx = dither_e6(solid(800, 600, (200, 120, 40)), 1024, 600)
    assert idx.size == (1024, 600)
    assert len(pack_e6(idx)) == 307_200


def test_contain_leaves_plain_white_bars():
    # a 1:1 dark picture on a 1024×600 panel: 600×600 in the middle, bars of 212 px each side
    idx = dither_e6(solid(300, 300, (40, 40, 40)), 1024, 600)
    assert values(idx, (0, 0, 212, 600)) == {E6_WHITE} and values(idx, (812, 0, 1024, 600)) == {E6_WHITE}
    assert values(idx, (212, 0, 812, 600)) != {E6_WHITE}


def test_cover_fills_the_panel():
    idx = dither_e6(solid(300, 300, (0, 0, 0)), 64, 32, fit=Fit.COVER)
    assert values(idx) == {0}


def test_crop_does_not_scale():
    idx = dither_e6(solid(10, 10, (0, 0, 0)), 30, 20, fit=Fit.CROP)
    assert values(idx, (10, 5, 20, 15)) == {0}
    assert idx.tobytes().count(0) == 100


def test_transparency_is_laid_on_white():
    idx = dither_e6(Image.new("RGBA", (8, 8), (0, 0, 0, 0)), 8, 8, fit=Fit.STRETCH)
    assert values(idx) == {E6_WHITE}


def test_rotation_is_clockwise():
    img = Image.new("RGB", (2, 1))
    img.putdata([(0, 0, 0), (255, 255, 255)])  # black left, white right
    turned = rotate(img, 90)
    assert turned.size == (1, 2)
    assert turned.getpixel((0, 0)) == (0, 0, 0)  # black is now on top


def test_split_layout_for_1200_wide():
    idx = Image.new("L", (1200, 2), 0)
    idx.paste(1, (600, 0, 1200, 2))  # right half white
    packed = pack_e6(idx)
    assert len(packed) == 1200
    assert packed[:600] == bytes(600)  # both left halves first
    assert packed[600:] == b"\x11" * 600


def test_preview_colours():
    img = preview(Image.frombytes("L", (3, 1), bytes([0, 1, 3])))
    assert img.getpixel((2, 0)) == E6_INKS["red"]

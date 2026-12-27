import io

import cv2
import numpy as np
import pytest
from conftest import fake_print, on_table
from PIL import Image

from shoebox import imaging as im


@pytest.mark.parametrize("angle", [-32, -14, -3, 0, 5, 18, 40])
@pytest.mark.parametrize("table", [(60, 82, 104), (30, 30, 30), (170, 190, 200)])
def test_finds_a_tilted_print(angle, table):
    pic, truth = on_table(fake_print(), angle, table=table)
    f = im.find_print(pic)
    err = np.abs(im.order(np.float32(f.corners) * [1280, 720]) - im.order(np.float32(truth) * [1280, 720])).max()
    assert f.sure, f.confidence
    assert err < 9


def test_finds_a_print_seen_at_an_angle():
    pic, truth = on_table(fake_print(), 10, skew=.12)
    f = im.find_print(pic)
    assert f.sure and np.abs(im.order(f.corners) - im.order(truth)).max() < .015


@pytest.mark.parametrize("make", [
    lambda: np.random.default_rng(3).integers(0, 255, (720, 1280, 3), np.uint8),
    lambda: np.full((720, 1280, 3), 128, np.uint8),
    lambda: cv2.GaussianBlur(np.random.default_rng(3).integers(0, 255, (720, 1280, 3), np.uint8), (0, 0), 40),
])
def test_is_not_sure_when_there_is_no_print(make):
    f = im.find_print(make())
    assert not f.sure and len(f.corners) == 4


def test_not_sure_when_white_on_white():
    pic, _ = on_table(np.full((420, 600, 3), 236, np.uint8), table=(236, 236, 236), noise=1)
    assert not im.find_print(pic).sure


def test_straighten_keeps_shape_and_picture():
    p = fake_print()
    pic, truth = on_table(p, 14)
    out = im.straighten(pic, truth)
    assert abs(out.shape[1] / out.shape[0] - 600 / 420) < .02
    assert np.abs(cv2.resize(out, (600, 420)).astype(int) - p).mean() < 6
    assert im.straighten(pic, truth, 90).shape[:2] == out.shape[:2][::-1]


@pytest.mark.parametrize("bad", [None, [], [[0, 0]] * 4, [[0, 0], [2, 0], [1, 1], [0, 1]], [[0, 0], [float("nan"), 0], [1, 1], [0, 1]], [[.1, .1], [.9, .1], [.3, .2], [.1, .9]]])
def test_bad_corners(bad):
    with pytest.raises(im.BadImage): im.check_corners(bad)


def test_cleanup_only_uses_each_pixels_own_value():
    """The promise about faces: one curve for each channel, nothing taken from neighbouring pixels."""
    a = np.clip(fake_print(seed=9).astype(int) // 2 + 70, 0, 255).astype(np.uint8)
    b = im.gentle_clean(a)
    for c in range(3):
        for v in np.unique(a[..., c]): assert len(np.unique(b[..., c][a[..., c] == v])) == 1
    shuffled = np.random.default_rng(1).permutation(a.reshape(-1, 3)).reshape(a.shape)
    if im.is_mono(shuffled) == im.is_mono(a):
        order = np.random.default_rng(1).permutation(a.shape[0] * a.shape[1])
        assert (im.gentle_clean(shuffled).reshape(-1, 3) == b.reshape(-1, 3)[order]).all()
    assert b.std() > a.std()


def test_mono_stays_mono():
    p = im.gentle_clean(fake_print(mono=True))
    assert (p[..., 0].astype(int) - p[..., 2]).max() == 0
    assert im.look_of(fake_print(mono=True))["tone"] == "black and white"


def test_open_image_limits(jpeg):
    assert im.open_image(jpeg, 8 << 20, 50_000_000).shape == (720, 1280, 3)
    with pytest.raises(im.BadImage, match="bigger than 8 MB"): im.open_image(b"x" * ((8 << 20) + 1), 8 << 20, 1)
    with pytest.raises(im.BadImage, match="too many pixels"): im.open_image(jpeg, 8 << 20, 1000)
    for junk in (b"", b"<svg/>", b"GIF89a" + b"0" * 50, jpeg[:200]):
        with pytest.raises(im.BadImage): im.open_image(junk, 8 << 20, 50_000_000)


def test_phone_rotation_is_respected():
    b = io.BytesIO(); i = Image.new("RGB", (400, 200)); e = i.getexif(); e[274] = 6; i.save(b, "JPEG", exif=e)
    assert im.open_image(b.getvalue(), 8 << 20, 10 ** 7).shape[:2] == (400, 200)

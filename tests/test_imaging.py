from pathlib import Path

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


def test_cleanup_only_uses_each_pixels_own_value(monkeypatch):
    """The promise about faces: one curve for each channel, nothing taken from neighbouring pixels."""
    a = np.clip(fake_print(seed=9).astype(int) // 2 + 70, 0, 255).astype(np.uint8)
    b = im.gentle_clean(a)
    for c in range(3):
        for v in np.unique(a[..., c]): assert len(np.unique(b[..., c][a[..., c] == v])) == 1
    order = np.random.default_rng(1).permutation(a.shape[0] * a.shape[1]); shuffled = a.reshape(-1, 3)[order].reshape(a.shape)
    monkeypatch.setattr(im, "is_mono", lambda _: False)                    # the same kind of print, only with its pixels moved around
    assert (im.gentle_clean(a) == b).all() and (im.gentle_clean(shuffled).reshape(-1, 3) == b.reshape(-1, 3)[order]).all()
    assert b.std() > a.std()


def test_mono_stays_mono():
    p = im.gentle_clean(fake_print(mono=True))
    assert (p[..., 0].astype(int) - p[..., 2]).max() == 0
    assert im.look_of(fake_print(mono=True))["tone"] == "black and white"


ROOT = Path(__file__).resolve().parents[1]
CASTS = {"none": (0, 0, 0), "cool": (18, 8, -14), "magenta": (8, -14, 10), "warm": (-20, 0, 15)}         # blue, green, red
GREY = ["gainesville-studio", "long-beach", "crystal-radio", "logging-camp", "lee-county-wagon", "proctor-family", "florida-trailer"]


def sample(id):
    """A sample print, cut from its table photo as the app does it."""
    t = cv2.imread(str(ROOT / "demo/table" / (id + ".jpg"))); return im.straighten(t, im.find_print(t).corners)


def fade(img, cast, colour, noise=0):
    """Less colour, less contrast, an even cast, camera noise and a phone's JPEG."""
    f = img.astype(np.float32); g = f.mean(2, keepdims=True); f = 45 + (g + (f - g) * colour) * 170 / 255 + np.float32(CASTS[cast]) + np.random.default_rng(1).normal(0, noise, f.shape)
    return cv2.imdecode(np.frombuffer(im.to_jpeg(np.clip(f, 0, 255).astype(np.uint8), 75), np.uint8), 1)


@pytest.mark.parametrize("cast", CASTS)
@pytest.mark.parametrize("id", ["brooklyn-street", "whinery-family", "pie-town-singing"])
def test_faded_colour_is_not_black_and_white(id, cast):
    p = sample(id)
    for colour in (.5, .3): assert im.look_of(fade(p, cast, colour))["tone"] == "faded colour" and not im.is_mono(fade(p, cast, colour))


@pytest.mark.parametrize("id", ["brooklyn-street", "whinery-family", "pie-town-singing"])
@pytest.mark.parametrize("cast", ["cool", "magenta"])
def test_very_faded_colour_with_a_cast(id, cast): assert im.look_of(fade(sample(id), cast, .25))["tone"] == "faded colour"


@pytest.mark.parametrize("id", GREY)
def test_a_cast_or_side_light_does_not_make_black_and_white_colour(id):
    p = cv2.cvtColor(cv2.cvtColor(sample(id), cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    for cast in CASTS: assert im.look_of(fade(p, cast, 1, noise=7))["tone"] == ("sepia" if cast == "warm" else "black and white"), cast
    side = np.linspace(-1, 1, p.shape[1])[None, :, None] * np.float32([-.08, 0, .08])                  # blue daylight on one side, a lamp on the other
    assert im.look_of(np.clip(p * (1 + side), 0, 255).astype(np.uint8))["tone"] == "black and white"
    p = p.copy(); cv2.putText(p, "7", (40, 70), 0, 1.5, (200, 60, 30), 4); assert im.is_mono(p)         # a number in blue ink


def test_samples_are_seen_for_what_they_are():
    tones = {"temple-yard": "sepia", "warren-brothers": "sepia", "whinery-family": "faded colour", "brooklyn-street": "faded colour", "pie-town-singing": "colour", **{g: "black and white" for g in GREY}}
    assert len(tones) == 12
    for id, tone in tones.items(): assert im.look_of(sample(id)) == {"tone": tone, "shape": "square" if id == "temple-yard" else "standard"}, id


@pytest.mark.parametrize("w,h,shape", [(500, 500, "square"), (500, 400, "standard"), (700, 500, "standard"), (600, 400, "standard"), (400, 600, "standard"), (500, 300, "standard"), (300, 500, "standard"), (900, 400, "wide"), (400, 900, "tall")])
def test_shapes(w, h, shape): assert im.look_of(fake_print(w, h))["shape"] == shape


def test_open_image_limits(jpeg):
    assert im.open_image(jpeg, 8 << 20, 50_000_000).shape == (720, 1280, 3)
    with pytest.raises(im.BadImage, match="bigger than 8 MB"): im.open_image(b"x" * ((8 << 20) + 1), 8 << 20, 1)
    with pytest.raises(im.BadImage, match="too many pixels"): im.open_image(jpeg, 8 << 20, 1000)
    for junk in (b"", b"<svg/>", b"GIF89a" + b"0" * 50, jpeg[:200]):
        with pytest.raises(im.BadImage): im.open_image(junk, 8 << 20, 50_000_000)


def test_phone_rotation_is_respected():
    b = io.BytesIO(); i = Image.new("RGB", (400, 200)); e = i.getexif(); e[274] = 6; i.save(b, "JPEG", exif=e)
    assert im.open_image(b.getvalue(), 8 << 20, 10 ** 7).shape[:2] == (400, 200)

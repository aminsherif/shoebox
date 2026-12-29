import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def fake_print(w=600, h=420, seed=1, mono=False):
    """A made-up print with a white border, soft shapes and some texture."""
    r = np.random.default_rng(seed)
    img = np.full((h, w, 3), 236, np.uint8)
    inner = cv2.resize(r.integers(40, 215, (6, 8, 3), np.uint8), (w - 36, h - 36), interpolation=cv2.INTER_CUBIC)
    if mono: inner = cv2.cvtColor(cv2.cvtColor(inner, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    img[18:-18, 18:-18] = inner
    cv2.circle(img, (w // 2, h // 2), 60, (90, 120, 160), -1)
    return img


def on_table(photo, angle=8, size=(720, 1280), table=(60, 82, 104), noise=6, skew=0.0, scale=1.0, seed=2):
    """Lay the print on a table as a webcam would see it. Returns the picture and the true corners, 0 to 1."""
    H, W = size; h, w = photo.shape[:2]
    r = np.random.default_rng(seed)
    bg = np.clip(np.full((H, W, 3), table, np.float32) + r.normal(0, noise, (H, W, 3)), 0, 255).astype(np.uint8)
    c = np.float32([[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]]) * scale
    a = np.deg2rad(angle); c = c @ np.float32([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    c[1] *= 1 - skew; c[2] *= 1 - skew / 2
    c += [W / 2, H / 2]
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), c.astype(np.float32))
    warped = cv2.warpPerspective(photo, M, (W, H)); mask = cv2.warpPerspective(np.full((h, w), 255, np.uint8), M, (W, H))[..., None] / 255.
    return (bg * (1 - mask) + warped * mask).astype(np.uint8), c / [W, H]


@pytest.fixture(autouse=True)
def the_gateway_is_fine():
    from shoebox import gateway
    gateway.QUIET = False; yield; gateway.QUIET = False


@pytest.fixture
def jpeg():
    from shoebox.imaging import to_jpeg
    return to_jpeg(on_table(fake_print())[0])

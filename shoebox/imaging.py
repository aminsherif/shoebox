"""Find the print, straighten it, and clean it gently. No AI touches the picture itself."""
import io
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageOps

SURE = 0.62            # below this the page asks the person to drag the corners
WORK = 900             # the long side used while looking for the print


HEIC = ("This is a HEIC photo, the format iPhones use, and I can't open those. Open it on the phone or computer, save or export it as JPEG, "
        "and use that copy. To avoid it next time, on the iPhone go to Settings, Camera, Formats, and choose Most Compatible.")


class BadImage(ValueError):
    """The message is shown to the person who sent the file."""


def open_image(data: bytes, max_bytes: int, max_pixels: int) -> np.ndarray:
    """Check an upload before decoding it, then return upright BGR pixels."""
    if len(data) > max_bytes: raise BadImage(f"That file is bigger than {max_bytes // (1024 * 1024)} MB. Please send a smaller one.")
    if data[4:8] == b"ftyp" and data[8:12] in (b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"mif1", b"msf1"): raise BadImage(HEIC)
    try:
        im = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
        w, h = im.size
        if w * h > max_pixels: raise BadImage("That picture has too many pixels. Please send a smaller one.")
        if min(w, h) < 120: raise BadImage("That picture is too small to scan.")
        im = ImageOps.exif_transpose(im).convert("RGB")
    except BadImage: raise
    except Exception: raise BadImage("I can't open that file. Please send a JPEG, PNG or WebP picture.") from None
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)


def to_jpeg(img: np.ndarray, quality=93) -> bytes:
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok: raise RuntimeError("could not write the picture")
    return buf.tobytes()


def fit(img: np.ndarray, longest: int) -> np.ndarray:
    h, w = img.shape[:2]
    s = longest / max(h, w)
    return img if s >= 1 else cv2.resize(img, (max(1, round(w * s)), max(1, round(h * s))), interpolation=cv2.INTER_AREA)


def order(pts) -> np.ndarray:
    """Top left, top right, bottom right, bottom left."""
    p = np.asarray(pts, np.float32).reshape(4, 2)
    c = p.mean(0)
    p = p[np.argsort(np.arctan2(p[:, 1] - c[1], p[:, 0] - c[0]))]      # clockwise on screen
    return np.roll(p, -int(np.argmin(p.sum(1))), axis=0)


@dataclass
class Found:
    corners: list          # four [x, y] pairs, each 0 to 1 of the width and height
    confidence: float
    @property
    def sure(self): return self.confidence >= SURE


def _masks(small):
    lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB).astype(np.float32)
    h, w = small.shape[:2]; b = max(4, min(h, w) // 40)
    rim = np.concatenate([lab[:b].reshape(-1, 3), lab[-b:].reshape(-1, 3), lab[:, :b].reshape(-1, 3), lab[:, -b:].reshape(-1, 3)])
    bg = np.median(rim, 0); spread = np.median(np.abs(rim - bg)) + 1
    far = np.clip(np.linalg.norm(lab - bg, axis=2), 0, 255).astype(np.uint8)
    close = np.ones((7, 7), np.uint8)
    otsu, m = cv2.threshold(far, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    yield cv2.morphologyEx(m, cv2.MORPH_CLOSE, close)
    for t in (max(8, spread * 4), max(14, otsu * .55)):
        yield cv2.morphologyEx((far > t).astype(np.uint8) * 255, cv2.MORPH_CLOSE, close)
    grey = cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    for lo, hi in ((30, 90), (60, 180)):
        yield cv2.dilate(cv2.Canny(grey, lo, hi), np.ones((5, 5), np.uint8))


def _edge_support(edges, quad):
    """How much of the outline really lies on an edge in the picture."""
    line = np.zeros(edges.shape, np.uint8)
    cv2.polylines(line, [quad.astype(np.int32)], True, 255, 1)
    on = line > 0
    return float((edges[on] > 0).mean()) if on.any() else 0.0


def find_print(img: np.ndarray) -> Found:
    small = fit(img, WORK)
    h, w = small.shape[:2]
    # A little noise reduction for finding only. The scan itself is cut from the untouched picture.
    look = cv2.bilateralFilter(small, 7, 40, 40)
    edges = cv2.dilate(cv2.Canny(cv2.cvtColor(look, cv2.COLOR_BGR2GRAY), 25, 80), np.ones((5, 5), np.uint8))
    best, score = None, 0.0
    for mask in _masks(look):
        found, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in sorted(found, key=cv2.contourArea, reverse=True)[:4]:
            hull = cv2.convexHull(c); area = cv2.contourArea(hull)
            if area < .06 * w * h: continue
            peri = cv2.arcLength(hull, True); quad = None
            for e in (.015, .02, .03, .045, .06):
                a = cv2.approxPolyDP(hull, e * peri, True)
                if len(a) == 4: quad = a.reshape(4, 2).astype(np.float32); break
            guess = quad is None
            if guess: quad = cv2.boxPoints(cv2.minAreaRect(hull))
            quad = order(quad); qa = cv2.contourArea(quad)
            if qa < .06 * w * h: continue
            solid = min(area, qa) / max(area, qa)                               # fills its own outline
            v = np.roll(quad, -1, 0) - quad; n = np.linalg.norm(v, axis=1) + 1e-6
            cos = np.abs((v * np.roll(v, -1, 0)).sum(1) / (n * np.roll(n, -1)))
            square = float(np.clip(1 - cos.max() / .5, 0, 1))                   # corners near 90 degrees
            sides = float(min(n[0], n[2]) / max(n[0], n[2]) * min(n[1], n[3]) / max(n[1], n[3]))
            shape = float(max(n[0] + n[2], n[1] + n[3]) / min(n[0] + n[2], n[1] + n[3]))
            m = 4; rim = ((quad[:, 0] < m) | (quad[:, 0] > w - m) | (quad[:, 1] < m) | (quad[:, 1] > h - m)).sum()
            s = .40 * _edge_support(edges, quad) + .25 * solid ** 2 + .15 * square + .10 * sides + .10 * min(1, qa / (.2 * w * h))
            s *= (1 - .17 * rim) * (.75 if guess else 1) * (.7 if shape > 2.6 else 1)
            if s > score: best, score = quad, s
    if best is None: return Found([[.06, .06], [.94, .06], [.94, .94], [.06, .94]], 0.0)
    # Sharpen the four corners against the real edges.
    grey = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    ref = cv2.cornerSubPix(grey, best.reshape(-1, 1, 2).copy(), (6, 6), (-1, -1), (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, .05)).reshape(4, 2)
    best = np.where((np.linalg.norm(ref - best, axis=1) < 8)[:, None], ref, best)
    return Found([[float(np.clip(x / w, 0, 1)), float(np.clip(y / h, 0, 1))] for x, y in best], round(float(min(score, 1)), 3))


def check_corners(corners) -> np.ndarray:
    try: p = np.asarray(corners, np.float64).reshape(4, 2)
    except (ValueError, TypeError): raise BadImage("I need four corners.") from None
    if not np.isfinite(p).all() or (p < -.01).any() or (p > 1.01).any(): raise BadImage("Those corners are outside the picture.")
    p = order(np.clip(p, 0, 1))
    if cv2.contourArea(p) < .005 or not cv2.isContourConvex(p): raise BadImage("Those corners cross over. Please drag them to the corners of the photo.")
    return p


def straighten(img: np.ndarray, corners, turn=0, longest=3000) -> np.ndarray:
    h, w = img.shape[:2]
    p = (check_corners(corners) * [w, h]).astype(np.float32)
    n = np.linalg.norm(np.roll(p, -1, 0) - p, axis=1)
    W, H = max(n[0], n[2]), max(n[1], n[3]); s = min(1, longest / max(W, H))
    W, H = max(16, round(float(W * s))), max(16, round(float(H * s)))
    p = p + (p.mean(0) - p) * min(.006, 5 / max(n))                     # a hair inside the edge, so no sliver of table shows
    M = cv2.getPerspectiveTransform(p.astype(np.float32), np.float32([[0, 0], [W - 1, 0], [W - 1, H - 1], [0, H - 1]]))
    out = cv2.warpPerspective(img, M, (W, H), flags=cv2.INTER_AREA if s < .6 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    return np.ascontiguousarray(np.rot90(out, -(int(turn) // 90) % 4))


def gentle_clean(img: np.ndarray, strength=.55) -> np.ndarray:
    """Lift faded colour and contrast with one fixed curve for each colour channel.

    Every pixel is changed only by its own old value. Nothing is sharpened, smoothed, filled in or guessed from
    its neighbours, so no wrinkle, eye or tooth can appear that the print did not have.
    """
    out = np.empty_like(img)
    mono = is_mono(img)
    lum = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    x = np.arange(256, dtype=np.float32)
    for c in range(3):
        lo, hi = np.percentile(lum if mono else img[..., c], (.7, 99.3))     # mono prints keep their own tone
        lo, hi = min(lo, 70), max(hi, 175)                                   # never stretch a dark or pale print too far
        full = np.clip((x - lo) * 255 / max(hi - lo, 1), 0, 255)
        curve = np.clip(x + (full - x) * strength, 0, 255).round().astype(np.uint8)
        out[..., c] = curve[img[..., c]]
    return out


def _colour(img: np.ndarray) -> dict:
    """How much real colour the print has, apart from any even cast.

    Toning, yellowing and a camera's cast follow the brightness, or drift slowly across the print. That part is fitted and
    taken away. What is left is colour that belongs to things in the picture, and even a very faded colour print has some.
    """
    small = cv2.GaussianBlur(fit(img, 200), (0, 0), 1.5)                    # smooths away camera noise
    lab = cv2.cvtColor(small.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)
    h, w = lab.shape[:2]; m = round(min(h, w) * .05); lab = lab[m:h - m, m:w - m]; h, w = lab.shape[:2]      # without the rim, where the table may show
    y, x = (v.ravel() for v in np.meshgrid(np.linspace(-1, 1, h), np.linspace(-1, 1, w), indexing="ij")); light = lab[..., 0].ravel() / 50 - 1
    fitted = np.stack([np.ones_like(x), light, light ** 2, light ** 3, x, y, x * x, y * y, x * y], 1); ab = lab[..., 1:].reshape(-1, 2).astype(np.float64)
    left = ab - fitted @ np.linalg.lstsq(fitted, ab, rcond=None)[0]
    far = np.linalg.norm(left, axis=1); left = left[far <= np.percentile(far, 98)]                          # a spot of ink or a small stain is not a colour print
    least, most = np.sqrt(np.clip(np.linalg.eigvalsh(np.cov(left.T)), 0, None))
    return {"spread": float(np.hypot(least, most)), "hues": float(least), "red": float(ab[:, 0].mean()), "yellow": float(ab[:, 1].mean())}


def _mono(c) -> bool:
    # Stains vary along one line, from grey to brown. Real colours go more than one way, which "hues" measures.
    # Black and white paper doesn't turn blue, cyan or magenta with age, but colour dyes do, so with such a cast less is enough.
    dyes = c["yellow"] < -3 or c["red"] > 8
    return not (c["hues"] > .55 or dyes and c["spread"] > .75)


def is_mono(img: np.ndarray) -> bool:
    """True for black and white or evenly toned (sepia) prints, whatever cast the camera gave them."""
    return _mono(_colour(img))


def look_of(img: np.ndarray) -> dict:
    """Plain facts about the print, used for the rough guess when AI is off and to match past corrections."""
    c = _colour(img); h, w = img.shape[:2]
    if _mono(c): tone = "sepia" if c["yellow"] > 7 else "black and white"
    else: tone = "faded colour" if c["yellow"] > 10 or c["red"] > 7 or c["spread"] < 3 or c["yellow"] < -5 and c["spread"] < 5 else "colour"
    ratio = max(h, w) / min(h, w)                                           # 4 by 6 is 1.5, and a 3 by 5 is 1.67
    return {"tone": tone, "shape": "square" if ratio < 1.08 else "standard" if ratio < 1.72 else "wide" if w > h else "tall"}

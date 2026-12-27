"""Make the sample photos the public demo uses, from originals listed in demo/photos.json.

    python scripts/build_demo.py ORIGINALS_FOLDER

ORIGINALS_FOLDER holds one <id>.jpg for each entry. For each it makes a print (with a white border), a thumbnail, and a
picture of that print lying crooked on a table, so a visitor's scan goes through the real edge finding.
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from shoebox import album, imaging  # noqa: E402
from shoebox.demo import Demo  # noqa: E402

D = ROOT / "demo"


def wood(w, h, seed, tone):
    r = np.random.default_rng(seed)
    plank = cv2.resize(r.normal(0, 1, (h // 3, 6)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    fine = cv2.GaussianBlur(r.normal(0, 1, (h, w)).astype(np.float32), (0, 0), sigmaX=22, sigmaY=.7) * 9
    light = np.linspace(1.08, .86, w)[None, :, None]
    return np.clip((np.float32(tone) + (plank * 7 + fine * 5)[..., None]) * light, 0, 255)


def as_print(img, item):
    img = imaging.fit(img, 1500); m = max(img.shape[:2]) // 26
    paper = (232, 240, 243) if item.get("old_paper", True) else (244, 246, 246)
    out = cv2.copyMakeBorder(img, m, m, m, m, cv2.BORDER_CONSTANT, value=paper)
    if item.get("border_stamp"):
        s = m / 52
        cv2.putText(out, item["border_stamp"], (out.shape[1] - int(270 * s) - m, out.shape[0] - int(m * .3)), cv2.FONT_HERSHEY_PLAIN, 2.1 * s, (105, 100, 98), max(1, round(2 * s)), cv2.LINE_AA)
    return out


def on_table(p, k):
    W, H = 1600, 1200; h, w = p.shape[:2]; s = .74 * min(W / w, H / h)
    a = np.deg2rad([-9, 6, 12, -5, 8, -13][k % 6]); c = np.float32([[-w, -h], [w, -h], [w, h], [-w, h]]) * s / 2
    c = c @ np.float32([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]); c *= np.float32([[.965], [.955], [1], [1.01]]); c += [W / 2, H / 2]
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), c.astype(np.float32))
    pic = cv2.warpPerspective(p, M, (W, H), flags=cv2.INTER_AREA).astype(np.float32); mask = cv2.warpPerspective(np.full((h, w), 1, np.float32), M, (W, H))
    bg = wood(W, H, k, [(58, 82, 112), (44, 60, 84), (86, 104, 122)][k % 3])
    shade = cv2.GaussianBlur(np.roll(mask, (9, 7), (0, 1)), (0, 0), 9)[..., None]
    return np.clip(bg * (1 - .5 * shade) * (1 - mask[..., None]) + pic * mask[..., None], 0, 255).astype(np.uint8), c / [W, H]


def main(src):
    items = json.loads((D / "photos.json").read_text(encoding="utf-8"))
    for d in ("photo", "thumb", "table"): (D / d).mkdir(exist_ok=True)
    for k, it in enumerate(items):
        img = cv2.imread(str(Path(src) / f"{it['id']}.jpg"))
        if it.get("crop"): x0, y0, x1, y1 = it["crop"]; h, w = img.shape[:2]; img = img[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)]
        p = as_print(img, it); t, truth = on_table(p, k)
        (D / "photo" / f"{it['id']}.jpg").write_bytes(imaging.to_jpeg(imaging.fit(p, 1400), 84)); (D / "thumb" / f"{it['id']}.jpg").write_bytes(imaging.to_jpeg(imaging.fit(p, 480), 80)); (D / "table" / f"{it['id']}.jpg").write_bytes(imaging.to_jpeg(t, 84))
        f = imaging.find_print(imaging.open_image((D / "table" / f"{it['id']}.jpg").read_bytes(), 8 << 20, 50_000_000)); err = np.abs(imaging.order(f.corners) - imaging.order(truth)).max()
        print(f"{it['id']:22} found {f.confidence:.2f} {'sure' if f.sure else 'NOT SURE'}  off by {err * 100:.1f}%")
    pdf = album.make([{**c, "path": D / "photo" / f"{c['id']}.jpg"} for c in Demo(D).cards()], "The sample box"); (D / "album.pdf").write_bytes(pdf); print("album", len(pdf) // 1024, "KB")


main(sys.argv[1])

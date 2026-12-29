"""A quick start: the front page goes out while the program still loads, and everything else waits for it."""
import gzip
import io
import re
import subprocess
import sys
import threading

import pytest

from shoebox import config, pages, shell, start
from shoebox.config import ROOT


def ask(door, path, method="GET", port="8080", **h):
    got = {}; body = b"".join(door({"REQUEST_METHOD": method, "PATH_INFO": path, "SERVER_PORT": port, "wsgi.input": io.BytesIO(), **h}, lambda s, hs, e=None: got.update(status=int(s[:3]), head=dict(hs)))); return got["status"], got["head"], body


@pytest.fixture
def door(tmp_path): return start.Door(config.Config(data=tmp_path, base_url="http://main", local_name="shoebox-main"))


def test_the_page_goes_out_before_the_program_is_ready(door):
    s, h, b = ask(door, "/"); assert s == 200 and b"Waking up the Sprite (a few seconds)" in b and b"{{" not in b and h["Cache-Control"] == "no-store" and h["Content-Security-Policy"].startswith("default-src 'self'")
    for path in re.findall(r'(?:src|href|poster)="(/static/[^"]+)"', b.decode()): assert path.endswith(".mp4") or ask(door, path)[0] == 200, path      # all it needs to be drawn
    s, h, b = ask(door, "/static/app.js", HTTP_ACCEPT_ENCODING="gzip, br"); assert h["Content-Encoding"] == "gzip" and gzip.decompress(b) == (config.HERE / "static/app.js").read_bytes() and len(b) < 25_000
    assert ask(door, "/demo/thumb/whinery-family.jpg")[2][:2] == b"\xff\xd8" and b"Greetings 1940" in ask(door, "/")[2] and b"Refused (403)" in ask(door, "/")[2]      # the photo, its saved answer and the proof don't wait


def test_everything_else_waits_and_a_crowd_is_asked_to_come_back(door):
    out = []; ts = [threading.Thread(target=lambda: out.append(ask(door, "/api/state"))) for _ in range(start.WAITING)]; [t.start() for t in ts]
    while door.room._value: pass
    s, h, b = ask(door, "/api/samples"); assert s == 503 and b'"waking":true' in b and h["Retry-After"] and out == [] and ask(door, "/")[0] == 200
    door.open(lambda env, go: (go("200 OK", []), [env["PATH_INFO"].encode()])[1]); [t.join(5) for t in ts]; assert [o[2] for o in out] == [b"/api/state"] * start.WAITING and ask(door, "/")[2] == b"/"      # from now on only the program answers


def test_every_page_has_the_icon(door, tmp_path):
    from test_app import Kit
    want = (config.HERE / "static/favicon.svg").read_bytes(); assert want.startswith(b"<svg") and len(want) < 1000
    for n in ("index", "review", "try"): assert (config.HERE / f"static/{n}.html").read_text().count('<link rel="icon" href="/static/favicon.svg" type="image/svg+xml">') == 1
    for path in ("/favicon.ico", "/static/favicon.svg"):
        s, h, b = ask(door, path); assert s == 200 and h["Content-Type"] == "image/svg+xml" and b == want
        r = Kit(tmp_path).app.test_client().get(path); assert r.status_code == 200 and r.mimetype == "image/svg+xml" and r.data == want and "Set-Cookie" not in r.headers


def test_the_early_page_never_answers_for_a_copy_or_anything_private(door):
    early = lambda path, method="GET", port="8080": door.early({"REQUEST_METHOD": method, "PATH_INFO": path, "SERVER_PORT": port})
    for path in ("/static/../config.py", "/static/fonts/../../config.py", "/demo/thumb/../photos.jpg", "/demo/photo/x.jpg", "/photo/0123456789abcdef/view.jpg", "/api/state", "/r/abc", "/static/review.html", "/static/none.js"): assert early(path) is None, path
    assert early("/") and early("/", "POST") is None
    for f in ("review.json", "retired.json"): (door.cfg.data / f).write_text("{}"); assert early("/") is None and early("/static/app.js") is None; (door.cfg.data / f).unlink()
    door.cfg.role = "vault"; assert early("/") and early("/", port="8081") is None


def test_the_early_page_is_the_same_as_the_real_one(door):
    from flask import Flask
    app = Flask("x", static_folder=None); app.after_request(pages.safe); pages.public(app, door.cfg, lambda: "http://main", shell.here(door.cfg)); c = app.test_client()
    for path in ("/", "/static/style.css"):
        s, h, b = ask(door, path); r = c.get(path); assert r.data == b and all(r.headers[k] == v for k, v in h.items()), path
    r = c.get("/static/app.js", headers={"Accept-Encoding": "gzip"}); assert r.headers["Content-Encoding"] == "gzip" and c.get("/static/app.js", headers={"Accept-Encoding": "gzip", "If-None-Match": r.headers["ETag"]}).status_code == 304


def test_the_door_opens_without_loading_the_heavy_parts():
    r = subprocess.run([sys.executable, "-c", "import sys, shoebox.start; print([m for m in ('flask', 'cv2', 'numpy', 'PIL') if m in sys.modules])"], cwd=ROOT, capture_output=True, text=True, timeout=30); assert r.stdout.strip() == "[]", r.stderr


def test_the_landing_page_goes_where_the_readme_says():
    page, readme = ((ROOT / f).read_text(encoding="utf-8") for f in ("docs/index.html", "README.md")); site = re.search(r'id="go" href="([^"]+?)/"', page)[1]; assert f"({site}" in readme and (ROOT / "docs/whinery.jpg").exists() and (ROOT / "demo/small/whinery-family.jpg").exists()


def test_a_late_answer_does_not_take_the_visitors_scan_away(tmp_path):
    from test_app import Kit
    k = Kit(tmp_path); new = lambda path: "visitor=" in (k.app.test_client().get(path).headers.get("Set-Cookie") or ""); assert new("/api/state") and new("/") and not any(new(p) for p in ("/api/samples", "/api/inside", "/api/ripple", "/api/health", "/demo/inside.json", "/static/app.js"))

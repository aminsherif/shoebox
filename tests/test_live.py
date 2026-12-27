"""The real program in its own process: Undo really stops and restarts it, and Ask Grandma really starts a second one."""
import http.cookiejar
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from conftest import fake_print, on_table

from shoebox.imaging import to_jpeg

ROOT = Path(__file__).resolve().parents[1]


class Browser:
    def __init__(self, base): self.base = base; self.o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def go(self, path, body=None, headers=None, raw=None):
        h = {"X-Shoebox": "1", **(headers or {})}; data = raw
        if body is not None: data = json.dumps(body).encode(); h["Content-Type"] = "application/json"
        with self.o.open(urllib.request.Request(self.base + path, data, h), timeout=30) as r: b = r.read()
        return json.loads(b) if b[:1] in b"{[n" else b
    def scan(self, seed=1):
        b = b'--q\r\nContent-Disposition: form-data; name="front"; filename="a.jpg"\r\nContent-Type: image/jpeg\r\n\r\n' + to_jpeg(on_table(fake_print(seed=seed))[0]) + b"\r\n--q--\r\n"
        id = self.go("/api/scan", raw=b, headers={"Content-Type": "multipart/form-data; boundary=q"})["id"]
        return self.go(f"/api/scan/{id}/save", {"date_from": "1984", "caption": f"Photo {seed}", "people": []})


@pytest.fixture
def live(tmp_path, request):
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    p = subprocess.Popen([sys.executable, "-m", "shoebox"], cwd=ROOT, env={**os.environ, "SHOEBOX_DATA": str(tmp_path / "data"), "SHOEBOX_PORT": str(port), "SHOEBOX_HOST": "127.0.0.1", "SHOEBOX_BACKEND": "local", **getattr(request, "param", {})})
    b = Browser(f"http://127.0.0.1:{port}"); up(b); b.go("/api/login", {"passcode": "shoebox"})
    yield b, tmp_path
    for f in tmp_path.glob("*.pid"): os.kill(int(f.read_text()), signal.SIGTERM)
    p.terminate(); p.wait(10)


def up(b, not_boot=None):
    for _ in range(150):
        try:
            h = b.go("/api/health")
            if h["boot"] != not_boot: return h
        except (urllib.error.URLError, OSError): pass
        time.sleep(.1)
    raise AssertionError("it did not come back")


def test_rewind_restarts_and_reconnects(live):
    b, tmp = live
    b.scan(1); b.go("/api/session/end", {}); b.scan(2)
    boot = b.go("/api/health")["boot"]; t = b.go("/api/undo", {})["ticket"]
    h = up(b, boot); assert h["undo"] is None
    assert [p["caption"] for p in b.go("/api/state")["family"]] == ["Photo 1"]            # still signed in, and only the last batch is gone
    assert b.go("/api/undo/finish", {"ticket": t})["set_aside"] == 1


def test_grandmas_copy_is_a_separate_computer(live):
    b, tmp = live
    p = b.scan(1); r = b.go("/api/review/create", {}); base, tok = r["url"].split("/r/")
    g = Browser(base); assert up(g)["role"] == "review"
    assert b"Do you remember these" in g.go(f"/r/{tok}")
    with pytest.raises(urllib.error.HTTPError): g.go("/api/state")
    g.go("/api/review/fix", {"photo_id": p["id"], "who": "Grandma", "date_from": "1961", "caption": "Our wedding", "people": ["Tesfaye"]}, {"X-Review-Token": tok})
    f = b.go("/api/review/pull", {})["fixes"]; b.go("/api/review/decide", {"ids": [f[0]["id"]], "accept": True})
    assert b.go("/api/state")["family"][0]["caption"] == "Our wedding"
    b.go("/api/review/close", {})
    time.sleep(.5)
    with pytest.raises((urllib.error.URLError, OSError)): g.go("/api/health")

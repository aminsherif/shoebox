"""The two-Sprite split: the front door in front, the vault behind it, as two real programs."""
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from types import SimpleNamespace

import pytest
from conftest import fake_print, on_table
from PIL import Image
from test_live import ROOT, Browser, up

from shoebox import config, web
from shoebox.imaging import to_jpeg

H = {"X-Shoebox": "1"}


def ports(n):
    s = [socket.socket() for _ in range(n)]
    for x in s: x.bind(("127.0.0.1", 0))
    out = [x.getsockname()[1] for x in s]
    for x in s: x.close()
    return out


@pytest.fixture
def pair(tmp_path):
    """Both, talking to each other over a real connection. `inside` is the vault's internal port, and `own` its ordinary one."""
    a, b, c = ports(3); env = {**os.environ, "SHOEBOX_HOST": "127.0.0.1", "SHOEBOX_BACKEND": "local"}; run = lambda **e: subprocess.Popen([sys.executable, "-m", "shoebox"], cwd=ROOT, env={**env, **e})
    vault = run(SHOEBOX_DATA=str(tmp_path / "vault"), SHOEBOX_PORT=str(a), SHOEBOX_VAULT_PORT=str(b), SHOEBOX_ROLE="vault")
    front = run(SHOEBOX_DATA=str(tmp_path / "web"), SHOEBOX_PORT=str(c), SHOEBOX_ROLE="web", SHOEBOX_VAULT_URL=f"http://127.0.0.1:{b}", SHOEBOX_BASE_URL="https://front.example")
    k = SimpleNamespace(own=Browser(f"http://127.0.0.1:{a}"), inside=Browser(f"http://127.0.0.1:{b}"), front=Browser(f"http://127.0.0.1:{c}"), vault=vault, tmp=tmp_path)
    try: up(k.own); up(k.front); yield k
    finally:
        for p in (vault, front): p.terminate()
        for p in (vault, front): p.wait(10)


def code(b, path, body=None, headers=None):
    try: b.go(path, body, headers); return 200
    except urllib.error.HTTPError as e: return e.code


def test_a_visitor_scans_through_the_front_door(pair):
    b = pair.front; assert b.go("/api/front") == {"ok": True, "role": "web"} and b.go("/api/state")["front"] is True and pair.own.go("/api/state")["front"] is False
    assert len(b.go("/api/inside")["photos"]) == len(b.go("/demo/inside.json")["photos"]) == 12
    p = b.scan(1); assert p["scope"] == "guest" and p["date_from"] == "1984" and b.go(p["thumb"])[:2] == b"\xff\xd8" and b.go(f"/photo/{p['id']}/download")[:2] == b"\xff\xd8"
    assert [x["id"] for x in b.go("/api/state")["mine"]] == [p["id"]]                                     # the visitor's cookie came along
    assert code(Browser(b.base), p["thumb"]) == 404 and code(pair.own, p["thumb"]) == 404                 # and somebody else doesn't get their photo
    s = b.go("/api/scan/sample/whinery-family", {}); b.go(f"/api/scan/{s['id']}/crop", {"corners": s["corners"]}); g = b.go(f"/api/scan/{s['id']}/date", {"ai": True, "live": True}); assert g["live"] and b.go(f"/api/scan/{s['id']}/steps") == {"steps": []}


def test_the_owner_is_not_served_at_the_front_door(pair):
    o = pair.own; o.go("/api/login", {"passcode": "shoebox"}); p = o.scan(2); cookie = "; ".join(f"{c.name}={c.value}" for h in o.o.handlers if hasattr(h, "cookiejar") for c in h.cookiejar); assert "owner=" in cookie
    for b in (pair.front, pair.inside):                                                                    # even with the owner's own cookie, and also right on the internal port
        s = b.go("/api/state", headers={"Cookie": cookie}); assert s["owner"] is False and "family" not in s
        assert code(b, p["thumb"], headers={"Cookie": cookie}) == 404 and code(b, "/api/login", {"passcode": "shoebox"}) in (403, 404)
        for path in ("/api/archive", "/api/folder", "/api/undo/status", "/api/review/photos", "/api/review/export", f"/api/photo/{p['id']}/history", "/album.pdf", "/r/abc"): assert code(b, path, headers={"Cookie": cookie}) == 404, path
        for path in ("/api/undo", "/api/review/create", "/api/review/decide", "/api/archive/retry", "/api/facts", "/api/timeline/sync", "/api/weekly", "/api/to-date", "/api/folder/start", f"/api/photo/{p['id']}/edit", "/api/session/start"): assert code(b, path, {}, {"Cookie": cookie}) == 404, path
    assert o.go("/api/archive")["name"] and len(o.go("/api/state")["family"]) == 1                          # at their own address everything works as before


def test_the_front_door_still_shows_the_samples_while_the_vault_is_away(pair):
    pair.vault.terminate(); pair.vault.wait(10); b = pair.front; page = b.go("/").decode()
    assert "No connectors attached" in page and 'content="https://front.example/static/share.jpg"' in page and "{{" not in page
    t = b.go("/api/ripple")["text"]; assert b.go("/api/ripple", {"was": t, "text": t + "- The baby: 1939\n", "approve": True})["ai_calls"] == 0
    assert b"Refused (403)" in b.go("/try/grandma") and b.go("/demo/photo/long-beach.jpg")[:2] == b"\xff\xd8" and b"deny *" in b.go("/demo/safety-proof.log")
    with pytest.raises(urllib.error.HTTPError) as e: b.go("/api/scan/sample/long-beach", {})
    assert e.value.code == 503 and "isn't answering" in json.loads(e.value.read())["error"]
    assert not (pair.tmp / "web/catalog.sqlite3").exists() and not (pair.tmp / "web/secret").exists()      # nothing to steal: no catalog and no signing key


# ---- what it passes on --------------------------------------------------------------------------------------------

@pytest.fixture
def door(tmp_path):
    """The front door alone, with a vault that writes down what it was sent."""
    from test_gateway import Fake
    f = Fake(); f.reply = lambda m, p, b: (200, {"ok": True}); return f, web.create(config.Config(data=tmp_path, role="web", vault_url=f.url, backend="sprite", org="ada")).test_client()


@pytest.mark.parametrize("host", ["shoebox-web-x7f2.sprites.app", "http--shoebox-web--default--ada.sprites.app"])
def test_it_needs_no_header_from_the_platform_and_passes_none_on(door, host):
    """Short addresses don't carry x-sprite-name or x-sprite-public-internet, so nothing may depend on them."""
    f, c = door; bad = {"x-sprite-name": "shoebox-main", "x-sprite-public-internet": "true", web.ADDRESS: "6.6.6.6", "Authorization": "Bearer x", "X-Review-Token": "t", "X-Weekly": "t", "Fly-Client-IP": "203.0.113.7"}
    c.set_cookie("visitor", "abc.def", domain=host); c.set_cookie("owner", "stolen", domain=host)
    for h in ({}, bad):
        f.seen.clear(); r = c.get("/api/state?owner=1", headers=h, base_url=f"https://{host}"); assert r.status_code == 200 and r.get_json(force=True) == {"ok": True}
        (_, path, sent, _), = f.seen; low = {k.lower(): v for k, v in sent.items()}; assert path == "/api/state" and low["cookie"] == "visitor=abc.def" and set(low) <= {"host", "user-agent", "x-shoebox", "cookie", "connection", "accept-encoding", web.ADDRESS.lower()}
        assert low.get(web.ADDRESS.lower()) == ("203.0.113.7" if h else None)                               # the platform's word for it, never the visitor's
    assert f'content="https://http--shoebox-web--default--ada.sprites.app/"' in c.get("/", base_url=f"https://{host}").get_data(as_text=True)


def test_only_the_listed_routes_go_through(door):
    f, c = door; id = "0123456789abcdef"
    for path in ("/api/archive", "/api/undo", "/photo/../api/state", f"/photo/{id}/raw.jpg", f"/photo/{id}/view.jpg/x", f"/api/scan/{id}/steps%0a", "/api/scan/ZZ/steps", "/r/token", "/v1/gateway/list", "/api/health/x", "//api/state", "/data/config.json"): assert c.get(path).status_code in (308, 404), path
    for path in ("/api/undo", "/api/facts", "/api/health", "/api/scan/x/save", f"/api/scan/{id}/steps", "/api/weekly"): assert c.post(path, json={}, headers=H).status_code == 404, path
    assert c.delete("/api/scan").status_code in (403, 404) and c.post("/api/scan/sample/long-beach", json={}).status_code == 403 and c.post("/api/login", json={}, headers=H).status_code == 403 and f.seen == []      # none of it reached the vault
    f.reply = lambda m, p, b: (302, b""); assert c.get("/api/state").status_code == 502


def test_a_picture_is_drawn_again_before_it_goes_on(door):
    f, c = door; im = Image.open(io.BytesIO(to_jpeg(on_table(fake_print())[0]))); x = Image.Exif(); x[0x010e] = "SECRET-NOTE"; b = io.BytesIO(); im.save(b, "JPEG", exif=x); data = b.getvalue() + b"TRAILING-PAYLOAD"
    assert c.post("/api/scan", data={"front": (io.BytesIO(data), "../../evil.php")}, headers=H).status_code == 200; (_, path, h, sent), = f.seen
    assert path == "/api/scan" and b"SECRET-NOTE" in data and not any(w in sent for w in (b"SECRET-NOTE", b"TRAILING-PAYLOAD", b"evil.php")) and Image.open(io.BytesIO(sent[sent.index(b"\xff\xd8"):])).size == im.size
    f.seen.clear(); assert c.post("/api/scan", data={"front": (io.BytesIO(b"\xff\xd8 not a picture"), "x.jpg")}, headers=H).status_code == 400 and c.post("/api/scan", headers=H).status_code == 400 and f.seen == []


def test_the_settings_are_checked(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOEBOX_DATA", str(tmp_path)); assert config.load().role == "" and not config.Config().web_name.startswith(config.Config().main_name)
    for k, v in (("SHOEBOX_ROLE", "root"), ("SHOEBOX_VAULT_URL", "https://evil.example/x?")):
        with monkeypatch.context() as m, pytest.raises(SystemExit): m.setenv(k, v); config.load()
    monkeypatch.setenv("SHOEBOX_VAULT_URL", "http://vault-api--shoebox-main.sprite.internal/"); assert config.load().vault_url == "http://vault-api--shoebox-main.sprite.internal"
    with pytest.raises(SystemExit, match="SHOEBOX_VAULT_URL"): web.create(config.Config(data=tmp_path, role="web"))


def test_the_internal_port_goes_by_the_port_and_not_by_a_header(tmp_path):
    from test_app import Kit
    k = Kit(tmp_path, role="vault"); k.add(k.owner, 1); at = lambda p: {"SERVER_PORT": str(p)}
    assert k.owner.get("/api/archive", environ_overrides=at(8080)).status_code == 200 and k.owner.get("/api/archive", environ_overrides=at(8081)).status_code == 404 and k.owner.get("/api/archive", headers={"X-Forwarded-Port": "8081", "X-Forwarded-Host": "vault-api--shoebox-main.sprite.internal:8081"}).status_code == 200
    k.cfg.role = ""; assert k.owner.get("/api/archive", environ_overrides=at(8081)).status_code == 200        # on one Sprite there is no such port
    k.cfg.role = "vault"; k.cfg.backend = "sprite"; (k.cfg.data / "review.json").write_text('{"token":"t"}'); inside = lambda name, path: k.guest.get(path, base_url=f"http://vault-api--{name}.sprite.internal", environ_overrides=at(8081)).status_code
    assert inside("shoebox-main", "/api/state") == 200 and inside("grandma-review", "/api/state") == 404      # it knows which computer it is from the internal address too


# ---- the script ---------------------------------------------------------------------------------------------------

FLY = '''#!{py}
import json, subprocess, sys
a = sys.argv[1:]; log = open("{tmp}/log", "a"); log.write(" ".join(a).replace("\\n", " ") + "\\n"); s = a[1:]
if s[:1] == ["info"] and "--json" in a: print('{{"organization":"ada-lovelace"}}')
if s[:2] == ["grants", "get"]: sys.exit(s[4] not in open("{tmp}/grants").read().split())
if s[:2] == ["network-policy", "set"]: log.write("policy " + sys.stdin.read() + "\\n")
if s[:2] == ["grants", "create"]: open("{tmp}/grants", "a").write(s[4] + " ")
if s[:2] == ["grants", "delete"]: open("{tmp}/grants", "w").write(" ".join(x for x in open("{tmp}/grants").read().split() if x != s[4]) + " ")
if s[:1] == ["exec"]:
    c = a[a.index("--") + 1:]
    if "--stdin" in a: sys.stdin.buffer.read()
    if "config.json" in c[-1]: sys.exit(subprocess.run(c, stdin=subprocess.DEVNULL).returncode)
    if "connectors" in c: print('{{"match": "%s"}}' % ("connected" if {leaky} else "restricted"))
    if c[0] == "curl": print("404" if "sprite.internal" in c[-1] else "000", end="")
'''
CURL = '''#!{py}
import sys
u = sys.argv[-1]; web = "shoebox-web" in u; open_ = "shoebox-public" in open("{tmp}/grants").read().split()
if "-w" in sys.argv: print("404" if web else "200" if open_ else "302", end="")
elif u.endswith("/api/front"): print('{{"ok":true,"role":"web"}}')
elif u.endswith("/api/health"): print('{{"ok":true,"role":"main"}}')
'''


@pytest.fixture
def split(tmp_path):
    bin, app, work = (tmp_path / n for n in ("bin", "app", "repo")); (app / ".venv/bin").mkdir(parents=True); bin.mkdir(); work.mkdir(); (app / "data").mkdir(); (app / "data/config.json").write_text('{"owner_hash": "h", "org": "ada-lovelace"}')
    (tmp_path / "grants").write_text("shoebox-public "); shutil.copytree(ROOT / "scripts", work / "scripts"); [(work / n).mkdir() for n in ("shoebox", "demo")]; (work / "requirements.txt").touch(); (work / "demo/photos.json").write_text("[]")
    def run(*a, leaky=False, script="deploy-split.sh", **env):
        (tmp_path / "log").write_text("")
        for f, t in ((bin / "fly", FLY), (bin / "curl", CURL), (app / ".venv/bin/python", '#!/bin/sh\nexec {py} "$@"\n')): f.write_text(t.format(py=sys.executable, tmp=tmp_path, leaky=leaky)); f.chmod(0o755)
        r = subprocess.run(["bash", f"scripts/{script}", *a], cwd=work, capture_output=True, text=True, timeout=100, env={**os.environ, "PATH": f"{bin}:{os.environ['PATH']}", "SHOEBOX_APP": str(app), "SHOEBOX_ORG": "personal", **env})
        return r, (tmp_path / "log").read_text(), json.loads((app / "data/config.json").read_text()), (tmp_path / "grants").read_text().split()
    return run


def test_the_split_is_set_up_and_only_closed_when_asked(split):
    r, log, c, grants = split(); assert r.returncode == 0 and "FAIL" not in r.stdout, r.stdout + r.stderr
    assert c == {"owner_hash": "h", "org": "ada-lovelace", "role": "vault"} and grants == ["shoebox-public", "shoebox-web-to-vault", "shoebox-web-public"] and "still public too" in r.stdout
    made = next(l for l in log.split("\n") if "grants create" in l and "vault" in l); assert "--source shoebox-web --target shoebox-main/vault-api" in made and "label" not in made      # by name, so Grandma's copy, which has the same label, is left out
    assert "create -o personal shoebox-web --label shoebox-front" not in log and "register -o personal shoebox-main vault-api --port 8081 --protocol http" in log and log.count('policy {"rules":[{"action":"deny","domain":"*"}]}') == 2
    web = next(l for l in log.split("\n") if "register" in l and "shoebox-web http" in l); assert "SHOEBOX_ROLE=web" in web and "SHOEBOX_VAULT_URL=http://vault-api--shoebox-main.sprite.internal" in web
    r, log, _, grants = split("close"); assert r.returncode == 0 and "shoebox-public" not in grants and "shoebox-review-public" in grants and "config update -o personal shoebox-main --url-auth sprite --private-access admins" in log, r.stdout + r.stderr
    r, log, _, grants = split(script="deploy.sh"); assert "stays private" in r.stdout and "shoebox-public" not in grants      # a later deploy doesn't open it again
    r, _, _, grants = split("open"); assert r.returncode == 0 and "shoebox-public" in grants


def test_the_split_closes_nothing_if_the_front_door_is_not_safe(split):
    r, _, _, _ = split(leaky=True); assert r.returncode == 1 and "may be able to use box" in r.stdout
    r, log, _, grants = split("close", leaky=True); assert r.returncode == 1 and "left as it is" in r.stderr and "shoebox-public" in grants and "config update" not in log
    r, *_ = split(SHOEBOX_WEB="shoebox-main-web"); assert r.returncode == 1 and "can't be called" in r.stderr


def test_the_front_door_never_shares_the_label_that_may_delete_sprites():
    t = (ROOT / "scripts/common.sh").read_text(); assert re.search(r"; LABEL=shoebox;", t) and re.search(r"WEB_LABEL=shoebox-front", t)
